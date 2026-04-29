'use strict';

/*
 * Probe possible dbKey candidates while WeChat handles backup logic.
 *
 * Hooks:
 *  - bcrypt.dll!BCryptDecrypt
 *  - advapi32.dll!CryptDecrypt
 *
 * It emits candidate 32-byte buffers as hex.
 */

function hexOf(ptr, size) {
  try {
    return Memory.readByteArray(ptr, size);
  } catch (e) {
    return null;
  }
}

function toHex(byteArray) {
  if (byteArray === null) return null;
  const u8 = new Uint8Array(byteArray);
  let out = '';
  for (let i = 0; i < u8.length; i++) {
    const h = u8[i].toString(16).padStart(2, '0');
    out += h;
  }
  return out;
}

function safeReadU32(ptr) {
  try {
    return ptr.readU32();
  } catch (e) {
    return 0;
  }
}

function ptrToU32(v) {
  try {
    if (v === null || v === undefined) return 0;
    if (typeof v === 'number') return v >>> 0;
    if (typeof v.toUInt32 === 'function') return v.toUInt32() >>> 0;
    if (typeof v.toInt32 === 'function') return v.toInt32() >>> 0;
    const s = String(v);
    if (s.startsWith('0x') || s.startsWith('0X')) return parseInt(s, 16) >>> 0;
    return parseInt(s, 10) >>> 0;
  } catch (e) {
    return 0;
  }
}

function emitCandidate(source, hex, meta) {
  if (!hex || hex.length !== 64) return;
  if (hex.startsWith('4d5a')) return; // Skip PE header noise ("MZ")
  send({
    type: 'candidate',
    source: source,
    key_hex: hex,
    meta: meta || {}
  });
}

function findExport(moduleName, exportName) {
  try {
    if (Module && typeof Module.findExportByName === 'function') {
      return Module.findExportByName(moduleName, exportName);
    }
  } catch (e) {}
  try {
    if (Module && typeof Module.getExportByName === 'function') {
      return Module.getExportByName(moduleName, exportName);
    }
  } catch (e) {}
  try {
    const resolver = new ApiResolver('module');
    const matches = resolver.enumerateMatches(`exports:${moduleName}!*${exportName}*`);
    if (matches && matches.length > 0) {
      return matches[0].address;
    }
  } catch (e) {}
  try {
    const resolver = new ApiResolver('module');
    const matches = resolver.enumerateMatches(`exports:*!${exportName}`);
    if (matches && matches.length > 0) {
      return matches[0].address;
    }
  } catch (e) {}
  return null;
}

function tryEmitPtr32(source, p, meta) {
  try {
    if (!p || p.isNull()) return;
    const hx = toHex(hexOf(p, 32));
    emitCandidate(source, hx, meta);
  } catch (e) {}
}

function hookWeixinOffsets() {
  let mod = null;
  try {
    mod = Process.findModuleByName('weixin.dll');
  } catch (e) {}
  if (!mod) {
    send({ type: 'log', level: 'warn', msg: 'weixin.dll not found in this process' });
    return;
  }

  // Offsets observed around BackupKey call path in this environment.
  const offsets = [0x2c9b4f, 0x2c9b54, 0x2c9b67];
  for (const off of offsets) {
    if (off >= mod.size) continue;
    const addr = mod.base.add(off);
    try {
      Interceptor.attach(addr, {
        onEnter(args) {
          const meta = { off: '0x' + off.toString(16) };
          tryEmitPtr32(`weixin+${off.toString(16)}:rcx`, this.context.rcx, meta);
          tryEmitPtr32(`weixin+${off.toString(16)}:rdx`, this.context.rdx, meta);
          tryEmitPtr32(`weixin+${off.toString(16)}:r8`, this.context.r8, meta);
          tryEmitPtr32(`weixin+${off.toString(16)}:r9`, this.context.r9, meta);
          // Windows x64 stack args start at rsp+0x20
          try {
            const rsp = this.context.rsp;
            const p5 = rsp.add(0x20).readPointer();
            const p6 = rsp.add(0x28).readPointer();
            tryEmitPtr32(`weixin+${off.toString(16)}:arg5`, p5, meta);
            tryEmitPtr32(`weixin+${off.toString(16)}:arg6`, p6, meta);
          } catch (e) {}
        },
        onLeave(retval) {
          const meta = { off: '0x' + off.toString(16), onLeave: true };
          tryEmitPtr32(`weixin+${off.toString(16)}:rax`, retval, meta);
        }
      });
      send({ type: 'log', level: 'info', msg: `Hooked weixin.dll+0x${off.toString(16)}` });
    } catch (e) {
      send({ type: 'log', level: 'warn', msg: `Hook weixin.dll+0x${off.toString(16)} failed: ${e}` });
    }
  }
}

function hookBCryptDecrypt() {
  const addr = findExport('bcrypt.dll', 'BCryptDecrypt');
  if (addr === null) {
    send({ type: 'log', level: 'warn', msg: 'BCryptDecrypt not found' });
    return;
  }

  Interceptor.attach(addr, {
    onEnter(args) {
      this.pbInput = args[1];
      this.cbInput = ptrToU32(args[2]);
      this.pbIV = args[4];
      this.cbIV = ptrToU32(args[5]);
      this.pbOutput = args[6];
      this.cbOutput = ptrToU32(args[7]);
      this.pcbResult = args[8];
    },
    onLeave(retval) {
      // NTSTATUS == 0 means success
      if (!retval.equals(0)) return;

      const outLen = this.pcbResult.isNull() ? this.cbOutput : safeReadU32(this.pcbResult);
      const inLen = this.cbInput;
      const lenCandidates = [outLen, inLen, this.cbOutput];

      const shouldTry = lenCandidates.some(v => v >= 32 && v <= 256);
      if (!shouldTry) return;

      if (!this.pbOutput.isNull() && this.cbOutput >= 32) {
        const hx = toHex(hexOf(this.pbOutput, 32));
        emitCandidate('BCryptDecrypt:pbOutput', hx, { outLen, inLen });
      }
      if (!this.pbInput.isNull() && this.cbInput >= 32) {
        const hx = toHex(hexOf(this.pbInput, 32));
        emitCandidate('BCryptDecrypt:pbInput', hx, { outLen, inLen });
      }
      if (!this.pbIV.isNull() && this.cbIV >= 32) {
        const hx = toHex(hexOf(this.pbIV, 32));
        emitCandidate('BCryptDecrypt:pbIV', hx, { outLen, inLen, cbIV: this.cbIV });
      }
    }
  });

  send({ type: 'log', level: 'info', msg: 'Hooked BCryptDecrypt' });
}

function hookCryptDecrypt() {
  const addr = findExport('advapi32.dll', 'CryptDecrypt');
  if (addr === null) {
    send({ type: 'log', level: 'warn', msg: 'CryptDecrypt not found' });
    return;
  }

  Interceptor.attach(addr, {
    onEnter(args) {
      this.pbData = args[4];
      this.pdwDataLen = args[5];
      this.inLen = this.pdwDataLen.isNull() ? 0 : safeReadU32(this.pdwDataLen);
    },
    onLeave(retval) {
      if (retval.toInt32() === 0) return;
      const outLen = this.pdwDataLen.isNull() ? this.inLen : safeReadU32(this.pdwDataLen);
      if (outLen < 32 || outLen > 256) return;
      if (this.pbData.isNull()) return;

      const hx = toHex(hexOf(this.pbData, 32));
      emitCandidate('CryptDecrypt:pbData', hx, { outLen, inLen: this.inLen });
    }
  });

  send({ type: 'log', level: 'info', msg: 'Hooked CryptDecrypt' });
}

hookBCryptDecrypt();
hookCryptDecrypt();
hookWeixinOffsets();
send({ type: 'log', level: 'info', msg: 'Probe ready. Trigger backup list in WeChat now.' });
