import pandas as pd

from f1fin import freeze as fz


def test_labels_recognised() -> None:
    for s in ["Title Partner", "Principal Partner", "Team Partners", "Technical Partners",
              "Team Supplier", "Team Licensee", "Our Partners", "Official Partner"]:
        assert fz.is_label(s), s
    assert not fz.is_label("Boeing")


def test_tier_from_label_only_highest_ranked_tier_is_top() -> None:
    aston = ["Partners", "Principal Partner", "Premium Partners", "Global Partners"]
    assert fz.tier_from_label("Title Partner", aston) == "title"
    assert fz.tier_from_label("Principal Partner", aston) == "top"
    assert fz.tier_from_label("Premium Partners", aston) == "other"
    rbr = ["Title Partner", "Team Partners", "Technical Partners"]
    assert fz.tier_from_label("Team Partners", rbr) == "other"


def test_clean_alt_and_digit_guard() -> None:
    assert fz.clean_alt("FinancialTimes-Mono-Black") == "Financial Times"
    assert fz.clean_alt("Maaden-Mono-Black 1") == "Maaden"
    assert fz.clean_alt("Glenfiddich 2026-Mono-Black") == "Glenfiddich"
    assert fz.match_name("Circle8", ["Circle", "Coinbase"]) is None
    assert fz.match_name("Morrison Foester", ["Morrison Foerster"]) == "Morrison Foerster"


def test_match_name_exact_alias_and_fuzzy() -> None:
    table = ["Hugo Boss (BOSS)", "Ma'aden", "Qualcomm Snapdragon", "Hewlett Packard Enterprise",
             "HP", "Eni"]
    assert fz.match_name("BOSS", table) == "Hugo Boss (BOSS)"
    assert fz.match_name("maaden", table) == "Ma'aden"
    assert fz.match_name("Snapdragon", table) == "Qualcomm Snapdragon"
    assert fz.match_name("Hewlett Packard Enterprise", table) == "Hewlett Packard Enterprise"
    assert fz.match_name("BlockDAG", table) is None


def test_slug_name() -> None:
    assert fz.slug_name("/partners/komatsu-v2") == "komatsu"
    assert fz.slug_name("/partners/new-era-0") == "new era"


def test_link_parser_carries_latest_label() -> None:
    html = ("<h2>Title Partner</h2><a href='/partners/title-partner-bwt'>BWT</a>"
            "<span>Premium Partner</span><a href='/partners/p-eni'><img alt='Eni logo'></a>")
    assert fz.extract_links(html, r"/partners/") == [("BWT", "Title Partner"),
                                                      ("Eni logo", "Premium Partner")]


def test_link_match_ignores_case() -> None:
    html = "<a href='https://x.com/en-GB/partner/JCB'><img alt='JCB-Mono-Black'></a>"
    assert fz.extract_links(html, r"/partners?/[a-z]") == [("JCB", "")]


def test_extract_audi_and_cadillac() -> None:
    audi = "<h3>Revolut<br/>Title Partner<br/></h3><h3>Bp &amp; Castrol<br/>Principal Partner</h3>"
    assert fz.extract_audi(audi) == [("Revolut", "Title Partner"),
                                     ("Bp & Castrol", "Principal Partner")]
    cad = "<h2>Claro</h2><h3>Official Telecommunications Partner</h3><h2>IFS</h2><h3>Official Technology Partner</h3>"
    assert [n for n, _ in fz.extract_cadillac(cad)] == ["Claro", "IFS"]


def test_compare_team_kinds() -> None:
    table = pd.DataFrame({"sponsor": ["Eni", "Adobe", "Renault"], "source_tier": ["Premium"] * 3,
                          "tier": ["top", "top", "owner_pu"], "status": ["listed", "listed", "owner"]})
    snap = [("Eni", "Team Partner"), ("BlockDAG", "Team Partner"), ("Renault", "Premium Partner")]
    kinds = {(r["kind"], r.get("table_sponsor", r.get("snapshot_name")))
             for r in fz.compare_team("X", snap, table, "u")}
    assert ("tier_label_diff", "Eni") in kinds  # Team Partner on page, top in table
    assert ("missing_from_table", "BlockDAG") in kinds
    assert ("not_on_snapshot", "Adobe") in kinds
    assert ("match", "Renault") in kinds
