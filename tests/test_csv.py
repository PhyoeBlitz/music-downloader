import pytest

from music_downloader import download_music as dm

URL1 = "https://music.youtube.com/watch?v=B2lmOei7qfk"
URL2 = "https://music.youtube.com/watch?v=-XlW-cyAdiw"
URL3 = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


def test_numbered_names_restart_per_category(write_csv):
    path = write_csv("name,category,link",
                     f"Duality,Slipknot,{URL1}",
                     f"Toxicity,SOAD,{URL2}",
                     f"Psychosocial,Slipknot,{URL3}")
    rows = list(dm.read_csv_rows(path))
    assert [r.final_name for r in rows] == ["01_Duality_0001", "01_Toxicity_0002", "02_Psychosocial_0003"]
    assert [r.track for r in rows] == [1, 1, 2]
    assert [r.title for r in rows] == ["Duality", "Toxicity", "Psychosocial"]
    assert rows[0].category == "Slipknot"


def test_plain_names(write_csv):
    path = write_csv("name,category,link", f"Duality,Slipknot,{URL1}")
    (row,) = dm.read_csv_rows(path, numbering=False)
    assert row.final_name == "Duality"
    assert row.code == "0001"


def test_blank_name_uses_video_title(write_csv):
    path = write_csv("name,category,link", f",Slipknot,{URL1}")
    for numbering in (True, False):
        (row,) = dm.read_csv_rows(path, numbering=numbering)
        assert row.final_name is None
        assert row.title is None


def test_several_links_in_one_cell(write_csv):
    path = write_csv("name,category,link", f'Duality,Slipknot,"{URL1}; {URL2}\n{URL3}"')
    rows = list(dm.read_csv_rows(path))
    assert [r.url for r in rows] == [URL1, URL2, URL3]
    assert rows[0].final_name == "01_Duality_0001"
    assert rows[1].final_name is None and rows[2].final_name is None
    assert [r.code for r in rows] == ["0001", "0002", "0003"]


def test_no_category_column(write_csv):
    path = write_csv("name,link", f"Duality,{URL1}")
    (row,) = dm.read_csv_rows(path)
    assert row.category == ""


def test_blank_category_goes_to_uncategorized(write_csv):
    path = write_csv("name,category,link", f"Duality,,{URL1}")
    (row,) = dm.read_csv_rows(path)
    assert row.category == "Uncategorized"


def test_japanese_and_alias_headers_with_bom(write_csv):
    path = write_csv("曲名,カテゴリ,リンク", f"Duality,Slipknot,{URL1}", bom=True)
    (row,) = dm.read_csv_rows(path)
    assert (row.title, row.category, row.url) == ("Duality", "Slipknot", URL1)

    path = write_csv("Song Name,Category,URL", f"Duality,Slipknot,{URL1}", name="b.csv")
    (row,) = dm.read_csv_rows(path)
    assert (row.title, row.category, row.url) == ("Duality", "Slipknot", URL1)


def test_unsafe_characters_are_replaced(write_csv):
    path = write_csv("name,category,link", f'"What? / Why: <Now>",AC/DC,{URL1}')
    (row,) = dm.read_csv_rows(path, numbering=False)
    assert row.final_name == "What_ _ Why_ _Now_"
    assert row.category == "AC_DC"


def test_missing_link_column_exits(write_csv):
    path = write_csv("name,category", "Duality,Slipknot")
    with pytest.raises(SystemExit):
        list(dm.read_csv_rows(path))


def test_song_tags(write_csv):
    path = write_csv("name,category,link", f"Duality,Slipknot,{URL1}")
    (row,) = dm.read_csv_rows(path)
    assert dm.song_tags(row, csv_tags=True, artist_from_category=False) == {"title": "Duality", "track": "1"}
    assert dm.song_tags(row, csv_tags=False, artist_from_category=True) == {
        "artist": "Slipknot", "album_artist": "Slipknot"}
    assert dm.song_tags(row, csv_tags=False, artist_from_category=False) == {}
