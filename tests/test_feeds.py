import json

from factsfirst import feeds

RSS = """<rss><channel><title>Politics</title>
<item><title><![CDATA[Senate passes the budget &amp; adjourns]]></title><link>https://www.foxnews.com/politics/budget?utm=1</link>
<description><![CDATA[<p>The vote was <b>52-48</b>.</p>]]></description><pubDate>Wed, 09 Dec 2026 14:35:03 GMT</pubDate></item>
<item><title>Watch live</title><link>https://www.foxnews.com/video/1</link><pubDate>Wed, 09 Dec 2026 14:00:00 GMT</pubDate></item>
</channel></rss>"""
ATOM = """<feed><title>Vox</title>
<entry><title type="html">Why the budget matters</title><link rel="alternate" type="text/html" href="https://www.vox.com/politics/1/budget"/>
<published>2026-12-08T22:26:53+00:00</published><summary type="html">&lt;p&gt;Explained.&lt;/p&gt;</summary></entry></feed>"""


def test_parse_reads_rss_items_with_cdata_and_skips_video_pages():
    assert feeds.parse(RSS) == [{"title": "Senate passes the budget & adjourns", "url": "https://www.foxnews.com/politics/budget?utm=1", "summary": "The vote was 52-48.", "at": 1796826903, "image": None}]


def test_parse_reads_atom_entries():
    assert feeds.parse(ATOM) == [{"title": "Why the budget matters", "url": "https://www.vox.com/politics/1/budget", "summary": "Explained.", "at": 1796768813, "image": None}]


def test_pull_labels_items_by_outlet_drops_old_ones_and_survives_a_dead_feed():
    def get(url):
        if "foxnews" in url:
            return RSS
        if "vox" in url:
            return ATOM
        raise OSError("dead")

    items = feeds.pull(get=get, now=1796826903 + 3600, max_age=86400 // 2)
    assert [(i["outlet"], i["lean"], i["title"]) for i in items] == [("Fox News", "right", "Senate passes the budget & adjourns")]


def item(outlet, title):
    return {"outlet": outlet, "lean": "left", "title": title, "url": f"https://x/{outlet}/{title}", "summary": "", "at": 1}


def test_cluster_keeps_stories_from_two_or_more_outlets_most_covered_first():
    items = [item("CNN", "a"), item("Fox News", "a2"), item("CNN", "b"), item("CNN", "b2"), item("BBC", "a3"), item("NPR", "c"), item("Vox", "c2")]
    reply = json.dumps({"stories": [
        {"title": "Same outlet twice", "items": [2, 3]},
        {"title": "Story C", "items": [5, 6, 99]},
        {"title": "Story A", "items": [0, 1, 4]},
    ]})
    stories = feeds.cluster(items, call=lambda *a: reply)
    assert [(s["title"], s["items"]) for s in stories] == [("Story A", [0, 1, 4]), ("Story C", [5, 6])]


def test_positions_average_each_outlet_over_the_axes_that_had_signal():
    leans = [
        {"outlet": "CNN", "economic": -1.0, "social": -2.0},
        {"outlet": "CNN", "economic": None, "social": -1.0},
        {"outlet": "CNN", "economic": None, "social": None},
        {"outlet": "BBC", "economic": None, "social": None},
    ]
    assert feeds.positions(leans) == [{"outlet": "CNN", "economic": -1.0, "social": -1.5, "tilt": -1.25, "loaded": None, "opinion": None, "local": None, "margin": dict.fromkeys(("economic", "social", "tilt", "loaded", "opinion", "local")), "n": 3, "scored": 2}]


def test_position_of_one_reader_is_none_without_signal():
    assert feeds.position([]) is None
    assert feeds.position([{"economic": 1, "social": None}, {"economic": 0, "social": None}]) == {"economic": 0.5, "social": None, "tilt": 0.5, "loaded": None, "opinion": None, "local": None, "margin": dict.fromkeys(("economic", "social", "tilt", "loaded", "opinion", "local")), "n": 2, "scored": 2}
    # Loaded wording is averaged over every article that has it, lean or no lean.
    assert feeds.position([{"economic": 1, "social": None, "loaded": 0.1}, {"economic": None, "social": None, "loaded": 0.3}])["loaded"] == 0.2


def test_story_for_finds_the_other_outlets_covering_an_article_from_the_feed(monkeypatch):
    items = [item("CNN", "a"), item("Fox News", "a2"), item("CNN", "a-again"), item("BBC", "a3"), item("NPR", "other")]
    items[0]["url"] = "https://www.cnn.com/2026/a?utm=1"
    monkeypatch.setattr(feeds, "feed", lambda: {"at": 1, "items": items, "stories": [{"title": "A", "items": [0, 1, 2, 3]}]})
    got = feeds.story_for("https://www.cnn.com/2026/a#top")
    assert [i["outlet"] for i in got] == ["Fox News", "BBC"]  # one per outlet, never the article's own outlet
    assert feeds.story_for("https://www.cnn.com/2026/unknown") == []


def test_parse_finds_the_item_image_wherever_the_feed_puts_it():
    def one(extra):
        return feeds.parse(f"<rss><item><title>T</title><link>https://x.com/a</link>{extra}<pubDate>Wed, 09 Dec 2026 14:35:03 GMT</pubDate></item></rss>")[0].get("image")

    assert one('<media:content url="https://i/a.jpg?w=1&amp;h=2" medium="image"/>') == "https://i/a.jpg?w=1&h=2"
    assert one('<media:thumbnail url="https://i/t.jpg"/>') == "https://i/t.jpg"
    assert one('<enclosure url="https://i/e.png" type="image/png"/>') == "https://i/e.png"
    assert one('<description>&lt;p&gt;&lt;img src="https://i/d.jpg" /&gt; text&lt;/p&gt;</description>') == "https://i/d.jpg"
    assert one('<enclosure url="https://i/audio.mp3" type="audio/mpeg"/>') is None


def test_cluster_keeps_a_known_topic_and_files_anything_else_under_other():
    items = [item("CNN", "a"), item("Fox News", "a2"), item("NPR", "c"), item("Vox", "c2")]
    reply = json.dumps({"stories": [{"title": "A", "items": [0, 1], "topic": "World"}, {"title": "C", "items": [2, 3], "topic": "Gossip"}]})
    assert [s["topic"] for s in feeds.cluster(items, call=lambda *a: reply)] == ["World", "Other"]


def test_card_gives_a_story_its_urls_split_and_the_teaser_from_its_saved_rewrite():
    members = [
        {"outlet": "CNN", "lean": "left", "url": "u1", "at": 5, "image": None, "title": "t"},
        {"outlet": "CNN", "lean": "left", "url": "u1b", "at": 9, "image": "i.jpg", "title": "t"},
        {"outlet": "Fox News", "lean": "right", "url": "u2", "at": 7, "image": None, "title": "t"},
    ]
    plain = feeds.card({"title": "Raw title", "topic": "World"}, members, {})
    assert plain == {"title": "Raw title", "topic": "World", "articles": members, "urls": ["u1", "u2"], "image": "i.jpg", "image_by": "CNN", "at": 9,
                     "split": {"left": 1, "centre": 0, "right": 1}, "ready": False}
    saved = {"u1\nu2": {"headline": "Neutral headline", "articles": [{"outlet": "CNN"}, {"outlet": "Fox News"}], "sentences": [
        {"text": "First fact.", "sources": [0, 1], "body": True}, {"text": "Fox News reported a detail here.", "sources": [1], "body": True}]}}
    ready = feeds.card({"title": "Raw title", "topic": "World"}, members, saved)
    assert (ready["title"], ready["ready"], ready["dek"], ready["hook"]) == ("Neutral headline", True, "First fact.", {"text": "Fox News reported a detail here.", "by": "Fox News"})
    assert ready["words"] == 8
    saved["u1\nu2"]["sentences"].append({"text": "CNN alone reported the bigger fact.", "sources": [0], "body": True})
    assert feeds.card({"title": "t"}, members, saved)["hook"]["by"] == "Fox News"  # the first, until one is picked
    saved["u1\nu2"]["standout"] = 2
    assert feeds.card({"title": "t"}, members, saved)["hook"] == {"text": "CNN alone reported the bigger fact.", "by": "CNN"}


def test_served_summary_counts_what_each_surface_showed_by_outlet_rating():
    shown = [
        {"surface": "news.google.com", "outlet": "CNN", "lean": "left", "title": "a"},
        {"surface": "news.google.com", "outlet": "CNN", "lean": "left", "title": "b"},
        {"surface": "news.google.com", "outlet": "Vox", "lean": "left", "title": "c"},
        {"surface": "news.google.com", "outlet": "Fox News", "lean": "right", "title": "d"},
        {"surface": "x.com", "outlet": "BBC", "lean": "centre", "title": "e"},
    ]
    got = feeds.served_summary(shown)
    assert got[0] == {"surface": "news.google.com", "n": 4, "split": {"left": 3, "centre": 0, "right": 1}, "outlets": [["CNN", 2], ["Fox News", 1], ["Vox", 1]]}
    assert got[1]["surface"] == "x.com" and got[1]["split"] == {"left": 0, "centre": 1, "right": 0}


def test_demo_seed_adds_only_marked_entries_and_undo_removes_exactly_those(monkeypatch):
    from factsfirst import demo, history

    history.record({"url": "https://www.cnn.com/real", "title": "Real"})
    arts = {f"https://www.cnn.com/{i}": {"outlet": "CNN", "title": f"t{i}", "economic": -1.0, "social": None, "label": "left"} for i in range(30)}
    monkeypatch.setattr(feeds, "leans", lambda: arts)
    monkeypatch.setattr(feeds, "feed", lambda: {"items": [{"outlet": "CNN", "lean": "left", "title": f"h{i}"} for i in range(40)]})
    read, shown = demo.seed()
    assert read == 17 and shown == 30 + 9 + 17
    assert sum(1 for e in history.entries() if not e.get("mock")) == 1
    demo.seed()  # seeding twice does not double up
    assert len(history.entries()) == 18
    demo.undo()
    assert [e["title"] for e in history.entries()] == ["Real"] and feeds.served() == []


def test_position_says_how_far_each_mean_could_be_off():
    p = feeds.position([{"economic": v, "social": v, "loaded": 0.2} for v in (-1, 0, 1)])
    assert p["tilt"] == 0 and p["margin"]["tilt"] == 1.13 and p["margin"]["loaded"] == 0  # 1.96 * 1 / sqrt(3)


def test_positions_can_count_only_news_or_only_opinion_pieces():
    leans = {"https://a.com/news/x": {"outlet": "A", "title": "T", "economic": 1, "social": 1, "opinion": 0.1},
             "https://a.com/opinion/y": {"outlet": "A", "title": "T", "economic": -1, "social": -1, "opinion": 0.1},
             "https://a.com/news/z": {"outlet": "A", "title": "T", "economic": -2, "social": -2, "opinion": 0.7}}  # reads as opinion
    assert feeds.positions(leans)[0]["tilt"] == -0.67
    assert feeds.positions(leans, "news")[0]["tilt"] == 1 and feeds.positions(leans, "opinion")[0]["tilt"] == -1.5


def test_agreement_counts_outlets_whose_text_lean_lands_on_their_rated_side():
    dots = [{"outlet": "L", "tilt": -1, "scored": 5}, {"outlet": "C", "tilt": 0.1, "scored": 5}, {"outlet": "R", "tilt": -0.6, "scored": 5},
            {"outlet": "R2", "tilt": 0.1, "scored": 5}, {"outlet": "few", "tilt": 2, "scored": 2}, {"outlet": "unrated", "tilt": 1, "scored": 9}]
    ratings = {"L": "left", "C": "centre", "R": "right", "R2": "right", "few": "left"}
    assert feeds.agreement(dots, ratings) == {"n": 4, "agree": 2, "opposite": 1}


def test_company_scores_each_article_by_which_side_covers_its_story_and_story_choice_averages_by_outlet():
    item = lambda outlet, lean, url: {"outlet": outlet, "lean": lean, "url": url}  # noqa: E731
    f = {"items": [item("A", "left", "a1"), item("L1", "left", "l1"), item("L2", "left", "l2"), item("R1", "right", "r1"), item("C", "centre", "c1"),
                   item("A", "left", "a2"), item("R1", "right", "r2")],
         "stories": [{"items": [0, 1, 2, 3, 4]}, {"items": [5, 6]}]}
    got = feeds.company(f)
    assert got["a1"] == {"outlet": "A", "score": -0.33} and got["r1"] == {"outlet": "R1", "score": -1.0} and got["c1"]["score"] == -0.5
    assert "a2" not in got  # one other outlet on the story says too little
    rows = {f"u{n}": {"outlet": "A", "score": -1.0} for n in range(4)} | {f"v{n}": {"outlet": "B", "score": 1.0} for n in range(4)} | {"w": {"outlet": "few", "score": 1.0}}
    assert feeds.story_choice(rows) == {"A": -1.11, "B": 0.89} and feeds.story_choice({}) == {}


def test_a_story_keeps_its_saved_rewrite_when_outlets_join_it_later():
    m = lambda outlet, url: {"outlet": outlet, "lean": "left", "url": url, "at": 1, "image": None, "title": "t"}  # noqa: E731
    members = [m("A", "a"), m("B", "b"), m("C", "c"), m("A", "a2")]
    assert feeds._links(members, {}) == ["a", "b", "c"]  # no rewrite yet: one article per outlet
    assert feeds._links(members, {"a\nb": {}}) == ["a", "b"]  # C joined after the rewrite: not written again
    assert feeds._links(members, {"a\nx\ny\nz": {}, "b": {}}) == ["a", "b", "c"]  # too little in common with either
    assert feeds.card({"title": "t"}, members, {"a\nb": {"headline": "H", "articles": [{}, {}], "sentences": [{"text": "S.", "sources": [0, 1]}]}})["urls"] == ["a", "b"]
