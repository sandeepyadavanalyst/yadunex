def test_world_builds(world):
    assert world.a.slug == "alpha"
    assert world.shared == world.b_admin
