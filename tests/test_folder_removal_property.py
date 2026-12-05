from hypothesis import given, settings
from hypothesis import strategies as st

from linxpad.models import Application, Folder
from tests.test_launcher_state import make_state

PAGE = 6


@st.composite
def layouts(draw):
    """Multi-page layout: loose apps and folders (>=2 members) on the main grid."""
    n_folders = draw(st.integers(1, 4))
    n_loose = draw(st.integers(PAGE, 3 * PAGE))
    sizes = [draw(st.integers(2, 4)) for _ in range(n_folders)]
    slots = n_loose + n_folders
    folder_slots = set(draw(st.permutations(range(slots)))[:n_folders])
    apps, folders = {}, {}
    folder_ids = []
    fi = 0
    li = 0
    for slot in range(slots):
        if slot in folder_slots:
            fid = f"f{fi}"
            folder_ids.append(fid)
            folders[fid] = Folder(id=fid, name=fid, app_ids=[], sort_id=slot)
            fi += 1
        else:
            aid = f"a{li}"
            apps[aid] = Application(id=aid, name=aid, exec=f"{aid}.desktop", sort_id=slot)
            li += 1
    mi = 0
    for fid, size in zip(folder_ids, sizes):
        for _ in range(size):
            aid = f"m{mi}"
            mi += 1
            apps[aid] = Application(
                id=aid, name=aid, exec=f"{aid}.desktop", sort_id=mi, folder_id=fid
            )
            folders[fid].app_ids.append(aid)
    member_ids = [a for a, v in apps.items() if v.folder_id]
    target = draw(st.sampled_from(member_ids))
    return apps, folders, target


# Feature: linxpad-packaging-hardening, Property 5
# **Validates: Requirements 4.1, 4.2, 4.3, 4.4**
@settings(max_examples=100)
@given(layouts())
def test_folder_member_removal_keeps_main_grid_sort_ids(layout):
    apps, folders, target = layout
    state = make_state(apps=apps, folders=folders)
    state.apps[target].scan_counter = state._absence_grace - 1
    before = {a.id: a.sort_id for a in state.apps.values() if a.folder_id is None}
    before.update({f.id: f.sort_id for f in state.folders.values()})
    folder_id = state.apps[target].folder_id

    found = [
        {"id": a.id, "name": a.name, "exec": a.exec} for a in state.apps.values() if a.id != target
    ]
    assert state.apply_scan_results(found)

    assert target not in state.apps
    assert target not in state.folders[folder_id].app_ids
    after = {a.id: a.sort_id for a in state.apps.values() if a.folder_id is None}
    after.update({f.id: f.sort_id for f in state.folders.values()})
    assert after == before
