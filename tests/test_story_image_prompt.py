from services.story_image_prompt import build_story_image_prompt


def test_prompt_compiles_style_characters_and_negative_constraints():
    result = build_story_image_prompt(
        {"visual_prompt": "一个女孩在雨天车站等车"},
        {
            "visual": {
                "style_preset_id": "warm_picture_book",
                "custom_style_prompt": "低饱和蓝绿色，雨后反光",
                "negative_prompt": "畸形手，模糊人脸",
                "character_profiles": [{"name": "小雨", "description": "短发，黄色雨衣，十岁"}],
                "reference_asset_ids": ["hero_ref"],
            }
        },
    )
    assert "一个女孩在雨天车站等车" in result["prompt"]
    assert "picture-book" in result["prompt"]
    assert "小雨: 短发，黄色雨衣，十岁" in result["prompt"]
    assert "低饱和蓝绿色" in result["prompt"]
    assert "畸形手" in result["negative_prompt"]
    assert result["reference_asset_ids"] == ["hero_ref"]


def test_prompt_has_a_safe_default_style():
    result = build_story_image_prompt({"visual_prompt": "夜晚的街道"}, {})
    assert result["style_id"] == "handdrawn_diary"
    assert "vertical 9:16 composition" in result["prompt"]
    assert "watermark" in result["negative_prompt"]
