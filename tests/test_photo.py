import json

from factsfirst import photo

JPEG = (b"\xff\xd8\xff" + b"0" * 5000, "image/jpeg")


def reply(**over):
    return json.dumps({"shows_person": True, "sure": True, "tag": "unflattering", "depiction": "Mid-shout, shot from below.", "reason": "The frame catches an open-mouthed grimace.", **over})


def test_describe_sends_the_image_and_caption_and_returns_the_reading():
    sent = {}

    def call(system, messages, schema):
        sent["content"] = messages[0]["content"]
        return reply()

    out = photo.describe("https://x/a.jpg", "The mayor on Tuesday.", "", "Headline", call=call, get=lambda url: JPEG)
    assert out == {"tag": "unflattering", "depiction": "Mid-shout, shot from below.", "reason": "The frame catches an open-mouthed grimace."}
    image, text = sent["content"]
    assert image["source"]["media_type"] == "image/jpeg" and image["source"]["type"] == "base64"
    assert "The mayor on Tuesday." in text["text"]


def test_describe_is_none_without_a_person_or_when_unsure_or_not_an_image():
    args = ("https://x/a.jpg", "", "", "T")
    assert photo.describe(*args, call=lambda *a: reply(shows_person=False), get=lambda url: JPEG) is None
    assert photo.describe(*args, call=lambda *a: reply(sure=False), get=lambda url: JPEG) is None
    assert photo.describe(*args, call=lambda *a: 1 / 0, get=lambda url: (b"<html>", "text/html")) is None
