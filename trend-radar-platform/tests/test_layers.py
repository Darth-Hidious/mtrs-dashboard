from trend_radar.layers import deep_merge


def test_layer_merge_and_delete():
    base = {"plugins": {"a": {"enabled": True, "config": {"x": 1, "y": 2}}}, "list": [1, 2]}
    overlay = {"plugins": {"a": {"config": {"y": 3, "x": {"$delete": True}}}}, "list": [9]}
    output = deep_merge(base, overlay)
    assert output["plugins"]["a"]["config"] == {"y": 3}
    assert output["list"] == [9]
