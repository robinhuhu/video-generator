const CITY_OPTIONS = [
    ["450100", "南宁"],
    ["450200", "柳州"],
    ["450300", "桂林"],
    ["450400", "梧州"],
    ["450500", "北海"],
    ["450600", "防城港"],
    ["450700", "钦州"],
    ["450800", "贵港"],
    ["450900", "玉林"],
    ["451000", "百色"],
    ["451100", "贺州"],
    ["451200", "河池"],
    ["451300", "来宾"],
    ["451400", "崇左"],
];

const CANVAS_WIDTH = 1600;
const CANVAS_HEIGHT = 900;

const annotationList = document.getElementById("annotationList");
const generateBtn = document.getElementById("generateBtn");
const statusEl = document.getElementById("status");
const previewImage = document.getElementById("previewImage");
const downloadLink = document.getElementById("downloadLink");
const layoutStage = document.getElementById("layoutStage");
const stageMapBox = document.getElementById("stageMapBox");
const autoLayoutBtn = document.getElementById("autoLayout");
const mapPathInput = document.getElementById("mapPath");
const titleInput = document.getElementById("title");
const subtitleInput = document.getElementById("subtitle");
const mapXInput = document.getElementById("mapX");
const mapYInput = document.getElementById("mapY");
const mapWidthInput = document.getElementById("mapWidth");
const mapHeightInput = document.getElementById("mapHeight");

let dragState = null;

const LAYOUT_PRESETS = {
    top: {
        ids: new Set(["451200", "450300", "450200"]),
        items: [
            { x: 190, y: 72, side: "top", box_width: 220 },
            { x: 800, y: 56, side: "top", box_width: 220 },
            { x: 1110, y: 130, side: "right", box_width: 210 },
        ],
    },
    left: {
        ids: new Set(["451000", "451400", "450100"]),
        items: [
            { x: 50, y: 180, side: "left", box_width: 220 },
            { x: 50, y: 330, side: "left", box_width: 220 },
            { x: 50, y: 500, side: "left", box_width: 220 },
        ],
    },
    right: {
        ids: new Set(["451100", "450400", "450800", "450900", "451300"]),
        items: [
            { x: 1240, y: 120, side: "right", box_width: 220 },
            { x: 1240, y: 250, side: "right", box_width: 220 },
            { x: 1240, y: 380, side: "right", box_width: 220 },
            { x: 1240, y: 500, side: "right", box_width: 220 },
            { x: 1040, y: 640, side: "bottom", box_width: 210 },
        ],
    },
    bottom: {
        ids: new Set(["450700", "450500", "450600"]),
        items: [
            { x: 680, y: 760, side: "bottom", box_width: 210 },
            { x: 980, y: 760, side: "bottom", box_width: 210 },
            { x: 1230, y: 760, side: "bottom", box_width: 210 },
        ],
    },
};

function cityOptions(selected) {
    return CITY_OPTIONS.map(([value, label]) => `<option value="${value}" ${value === selected ? "selected" : ""}>${label}</option>`).join("");
}

function defaultAnnotation() {
    return {
        region_id: "450100",
        title: "南宁",
        side: "left",
        color: "#4fa3ff",
        x: 90,
        y: 240,
        box_width: 220,
        lines: ["请输入说明内容"],
    };
}

function refreshAnnotationTitles() {
    Array.from(annotationList.children).forEach((card, idx) => {
        const title = card.querySelector(".annotation-head strong");
        if (title) title.textContent = `说明框 ${idx + 1}`;
        card.dataset.index = String(idx);
    });
}

function bindAnnotationCard(card) {
    card.querySelector(".remove-btn").addEventListener("click", () => {
        card.remove();
        refreshAnnotationTitles();
        renderLayoutStage();
    });
    card.addEventListener("input", renderLayoutStage);
    card.addEventListener("change", renderLayoutStage);
}

function addAnnotation(data = defaultAnnotation()) {
    const index = annotationList.children.length + 1;
    const card = document.createElement("div");
    card.className = "annotation";
    card.innerHTML = `
        <div class="annotation-head">
            <strong>说明框 ${index}</strong>
            <button type="button" class="remove-btn">删除</button>
        </div>
        <label>地区</label>
        <select class="region-id">${cityOptions(data.region_id)}</select>
        <label>标题</label>
        <input class="title" value="${escapeHtml(data.title || "")}">
        <div class="grid">
            <div>
                <label>方向</label>
                <select class="side">
                    <option value="left" ${data.side === "left" ? "selected" : ""}>左侧</option>
                    <option value="right" ${data.side === "right" ? "selected" : ""}>右侧</option>
                    <option value="top" ${data.side === "top" ? "selected" : ""}>顶部</option>
                    <option value="bottom" ${data.side === "bottom" ? "selected" : ""}>底部</option>
                </select>
            </div>
            <div>
                <label>颜色</label>
                <input class="color" type="color" value="${data.color || "#4fa3ff"}">
            </div>
            <div>
                <label>X</label>
                <input class="x" type="number" value="${data.x ?? 90}">
            </div>
            <div>
                <label>Y</label>
                <input class="y" type="number" value="${data.y ?? 240}">
            </div>
            <div>
                <label>框宽</label>
                <input class="box-width" type="number" value="${data.box_width ?? 220}">
            </div>
        </div>
        <label>内容（每行一条）</label>
        <textarea class="lines">${escapeHtml((data.lines || []).join("\n"))}</textarea>
    `;
    bindAnnotationCard(card);
    annotationList.appendChild(card);
    refreshAnnotationTitles();
    renderLayoutStage();
}

function getCardValue(card, selector, fallback = "") {
    return card.querySelector(selector)?.value ?? fallback;
}

function getAnnotations() {
    return Array.from(annotationList.children).map((card, index) => ({
        index,
        region_id: getCardValue(card, ".region-id", "450100"),
        title: getCardValue(card, ".title", "").trim(),
        side: getCardValue(card, ".side", "right"),
        color: getCardValue(card, ".color", "#4fa3ff"),
        x: Number(getCardValue(card, ".x", 0)),
        y: Number(getCardValue(card, ".y", 0)),
        box_width: Number(getCardValue(card, ".box-width", 220)),
        lines: getCardValue(card, ".lines", "").split(/\r?\n/).map((line) => line.trim()).filter(Boolean),
    }));
}

function collectPayload() {
    const annotations = getAnnotations();
    const regionStyles = {};
    annotations.forEach((item) => {
        regionStyles[item.region_id] = {
            name: item.title || getCityLabel(item.region_id),
            fill: item.color,
        };
    });
    return {
        echarts_map_js_path: mapPathInput.value.trim(),
        title: titleInput.value.trim(),
        subtitle: subtitleInput.value.trim(),
        map: {
            box: {
                x: Number(mapXInput.value || 260),
                y: Number(mapYInput.value || 160),
                width: Number(mapWidthInput.value || 700),
                height: Number(mapHeightInput.value || 480),
            },
        },
        region_styles: regionStyles,
        annotations,
    };
}

function getCityLabel(regionId) {
    return CITY_OPTIONS.find(([value]) => value === regionId)?.[1] || regionId;
}

function escapeHtml(value) {
    return String(value || "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
}

function canvasToStageX(value) {
    return (value / CANVAS_WIDTH) * layoutStage.clientWidth;
}

function canvasToStageY(value) {
    return (value / CANVAS_HEIGHT) * layoutStage.clientHeight;
}

function stageToCanvasX(value) {
    return Math.round((value / layoutStage.clientWidth) * CANVAS_WIDTH);
}

function stageToCanvasY(value) {
    return Math.round((value / layoutStage.clientHeight) * CANVAS_HEIGHT);
}

function updateCardPosition(index, nextX, nextY) {
    const card = annotationList.children[index];
    if (!card) return;
    const xInput = card.querySelector(".x");
    const yInput = card.querySelector(".y");
    if (xInput) xInput.value = String(nextX);
    if (yInput) yInput.value = String(nextY);
}

function applyAutoLayout() {
    const cards = Array.from(annotationList.children);
    const buckets = {
        top: [],
        left: [],
        right: [],
        bottom: [],
        fallback: [],
    };

    cards.forEach((card) => {
        const regionId = getCardValue(card, ".region-id", "450100");
        if (LAYOUT_PRESETS.top.ids.has(regionId)) {
            buckets.top.push(card);
        } else if (LAYOUT_PRESETS.left.ids.has(regionId)) {
            buckets.left.push(card);
        } else if (LAYOUT_PRESETS.bottom.ids.has(regionId)) {
            buckets.bottom.push(card);
        } else if (LAYOUT_PRESETS.right.ids.has(regionId)) {
            buckets.right.push(card);
        } else {
            buckets.fallback.push(card);
        }
    });

    ["top", "left", "right", "bottom"].forEach((groupKey) => {
        const preset = LAYOUT_PRESETS[groupKey];
        buckets[groupKey].forEach((card, index) => {
            const slot = preset.items[Math.min(index, preset.items.length - 1)];
            card.querySelector(".side").value = slot.side;
            card.querySelector(".x").value = String(slot.x);
            card.querySelector(".y").value = String(slot.y + (index >= preset.items.length ? (index - preset.items.length + 1) * 88 : 0));
            card.querySelector(".box-width").value = String(slot.box_width);
        });
    });

    buckets.fallback.forEach((card, index) => {
        card.querySelector(".side").value = "right";
        card.querySelector(".x").value = "1240";
        card.querySelector(".y").value = String(140 + index * 110);
        card.querySelector(".box-width").value = "220";
    });

    renderLayoutStage();
    statusEl.textContent = "已按参考图方向自动排版";
}

function renderLayoutStage() {
    const payload = collectPayload();
    const mapBox = payload.map.box;

    stageMapBox.style.left = `${canvasToStageX(mapBox.x)}px`;
    stageMapBox.style.top = `${canvasToStageY(mapBox.y)}px`;
    stageMapBox.style.width = `${canvasToStageX(mapBox.width)}px`;
    stageMapBox.style.height = `${canvasToStageY(mapBox.height)}px`;

    Array.from(layoutStage.querySelectorAll(".stage-annotation")).forEach((node) => node.remove());
    payload.annotations.forEach((item, index) => {
        const node = document.createElement("div");
        node.className = "stage-annotation";
        node.dataset.index = String(index);
        node.style.left = `${canvasToStageX(item.x)}px`;
        node.style.top = `${canvasToStageY(item.y)}px`;
        node.style.width = `${Math.max(90, canvasToStageX(item.box_width))}px`;
        node.style.borderColor = item.color;
        node.style.boxShadow = `0 6px 20px ${item.color}33`;
        node.innerHTML = `
            <div class="stage-annotation-title" style="color:${item.color}">${escapeHtml(item.title || getCityLabel(item.region_id))}</div>
            <div class="stage-annotation-line">${escapeHtml(item.lines[0] || "拖动调整位置")}</div>
        `;
        node.addEventListener("mousedown", beginAnnotationDrag);
        layoutStage.appendChild(node);
    });
}

function beginAnnotationDrag(event) {
    const target = event.currentTarget;
    const rect = target.getBoundingClientRect();
    dragState = {
        index: Number(target.dataset.index),
        offsetX: event.clientX - rect.left,
        offsetY: event.clientY - rect.top,
    };
    document.body.classList.add("dragging");
}

function onAnnotationDrag(event) {
    if (!dragState) return;
    const stageRect = layoutStage.getBoundingClientRect();
    const targetWidth = canvasToStageX(Number(getCardValue(annotationList.children[dragState.index], ".box-width", 220)));
    const nextStageX = Math.min(
        Math.max(0, event.clientX - stageRect.left - dragState.offsetX),
        Math.max(0, layoutStage.clientWidth - targetWidth),
    );
    const nextStageY = Math.min(
        Math.max(0, event.clientY - stageRect.top - dragState.offsetY),
        Math.max(0, layoutStage.clientHeight - 40),
    );
    updateCardPosition(dragState.index, stageToCanvasX(nextStageX), stageToCanvasY(nextStageY));
    renderLayoutStage();
}

function endAnnotationDrag() {
    if (!dragState) return;
    dragState = null;
    document.body.classList.remove("dragging");
}

async function generate() {
    generateBtn.disabled = true;
    statusEl.textContent = "生成中...";
    try {
        const res = await fetch("/api/render", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(collectPayload()),
        });
        const data = await res.json();
        if (!res.ok || data.error) {
            throw new Error(data.error || "生成失败");
        }
        previewImage.src = `${data.image_url}?t=${Date.now()}`;
        downloadLink.href = data.image_url;
        downloadLink.style.display = "";
        statusEl.textContent = `已生成: ${data.path}`;
    } catch (error) {
        statusEl.textContent = error.message || "生成失败";
    } finally {
        generateBtn.disabled = false;
    }
}

document.getElementById("addAnnotation").addEventListener("click", () => addAnnotation());
generateBtn.addEventListener("click", generate);
if (autoLayoutBtn) autoLayoutBtn.addEventListener("click", applyAutoLayout);
document.addEventListener("mousemove", onAnnotationDrag);
document.addEventListener("mouseup", endAnnotationDrag);
[mapXInput, mapYInput, mapWidthInput, mapHeightInput, titleInput, subtitleInput].forEach((input) => {
    input.addEventListener("input", renderLayoutStage);
});
window.addEventListener("resize", renderLayoutStage);

addAnnotation({
    region_id: "450100",
    title: "南宁",
    side: "left",
    color: "#4fa3ff",
    x: 90,
    y: 240,
    box_width: 220,
    lines: ["商超备货充足", "配送及时"],
});
addAnnotation({
    region_id: "450300",
    title: "桂林",
    side: "right",
    color: "#7ecb66",
    x: 1030,
    y: 150,
    box_width: 220,
    lines: ["景区周边供应稳定"],
});
addAnnotation({
    region_id: "451000",
    title: "百色",
    side: "left",
    color: "#ff7b8f",
    x: 90,
    y: 430,
    box_width: 220,
    lines: ["重点县域保供"],
});
applyAutoLayout();
