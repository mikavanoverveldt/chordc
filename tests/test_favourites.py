from chordc.web.service import EditorService

FAV = EditorService.FAVOURITES


def starred(service):
    return sorted(c["path"] for c in service.library()["charts"]
                  if c.get("favourite"))


def test_star_follows_the_chart_and_stays_out_of_it(tmp_path):
    (tmp_path / "a.txt").write_text("C G\n", "utf-8")
    (tmp_path / "b.txt").write_text("D A\n", "utf-8")
    service = EditorService(tmp_path)
    service.update_compilation(FAV, add=["a.txt"])
    library = service.library()
    assert starred(service) == ["a.txt"]
    assert library["compilations"] == []  # not offered as a set list
    assert (tmp_path / "a.txt").read_text("utf-8") == "C G\n"

    service.create("set", folder=True)
    service.rename("a.txt", "set/a.txt")
    assert starred(EditorService(tmp_path)) == ["set/a.txt"]

    deleted = service.delete("set/a.txt")
    assert starred(service) == []
    service.restore(deleted["trash_id"])
    assert starred(service) == ["set/a.txt"]

    service.update_compilation(FAV, remove=["set/a.txt"])
    assert starred(service) == []


def test_a_new_chart_does_not_inherit_an_old_star(tmp_path):
    service = EditorService(tmp_path)
    service.create("a.txt", "C\n")
    service.update_compilation(FAV, add=["a.txt"])
    service.delete("a.txt")
    service.create("a.txt", "G\n")
    assert starred(service) == []


def test_a_compilation_may_still_be_called_favourites(tmp_path):
    service = EditorService(tmp_path)
    service.create("a.txt", "C\n")
    service.update_compilation(FAV, add=["a.txt"])
    service.create_compilation("Favourites")
    assert [b["name"] for b in service.library()["compilations"]] == ["Favourites"]
