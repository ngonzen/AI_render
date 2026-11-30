from render_ai import demo

BRIEF = {"building_type": "tiệm bánh mì", "space": "mặt tiền", "style": "ấm, công nghiệp nhẹ",
         "brand_colors": ["#c0392b"], "materials": ["gỗ sồi", "thép sơn đỏ"], "lighting": "nắng chiều",
         "budget": "", "must_keep": ["mép quầy", "khung sắt đỏ C01-C02", "tường A trắng", "hai bồn rửa"]}
MATERIALS = {"COUNTER": "oak", "C01": "red steel", "C02": "red steel", "A": "white plaster", "SINK": "steel"}
LIGHT = {"time": "17:00", "warmth": "warm", "direction": "from left"}


def build_project(pipe, *, views=("front", "left", "right"), with_post=True, joint=True, export_ready=True):
    """Drive a full project to an exportable state using stubs. Returns ids."""
    pid = pipe.create_project("Bakery")
    pipe.save_brief(pid, BRIEF)
    pipe.set_materials(pid, MATERIALS)
    dids = pipe.propose_directions(pid)
    cids = pipe.generate_concepts(pid, dids[:2])
    concept = cids[0]
    pipe.approve_concept(concept)
    ids = {"pid": pid, "concept": concept, "views": {}, "renders": {}, "posts": {}}
    for name in views:
        vid = pipe.add_view(pid, name, demo.lineart_png(name), primary=(name == "front"), light_group="shopfront")
        for r in demo.regions(name):
            pipe.add_region(vid, r["code"], r["name"], material=r["material"], visibility=r["visibility"],
                            box=r["box"], shared=r["shared"])
        ids["views"][name] = vid
    pipe.set_light(pid, "shopfront", LIGHT)
    front = ids["views"]["front"]
    ra = pipe.render_view(front)
    pipe.approve(ra)
    pipe.crop_samples(ra)
    ids["renders"]["front"] = ra
    for name, vid in ids["views"].items():
        if name != "front":
            ids["renders"][name] = pipe.render_view(vid)
            pipe.approve(ids["renders"][name])
    if with_post:
        for name, vid in ids["views"].items():
            ids["posts"][name] = pipe.postprocess_view(vid)
            pipe.approve(ids["posts"][name])
    if joint:
        pipe.approve_joint(pid, pipe.shared_detail_codes(pid))
    return ids
