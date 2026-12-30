"""The farmer menu includes a way to ask for data deletion."""

from app.services.whatsapp.menu import MAIN_MENU_SECTIONS


def test_menu_includes_delete_my_data() -> None:
    rows = [row for section in MAIN_MENU_SECTIONS for row in section["rows"]]
    ids = [row["id"] for row in rows]

    assert "delete_request" in ids
    assert len(rows) <= 10
    delete_row = next(row for row in rows if row["id"] == "delete_request")
    assert delete_row["title"] == "Delete My Data"
