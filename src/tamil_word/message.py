"""Build the channel post from templates/daily.txt."""

from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[2] / "templates" / "daily.txt"
SOURCE = "\nமூலம்: தமிழ் விக்சனரி ({license})\n{url}\n"


def render(
    *,
    english: str,
    tamil: list[str],
    url: str,
    license: str,
    heading: str,
    hashtag: str,
    include_source: bool = True,
    template: str | None = None,
) -> str:
    if len(tamil) == 1:
        tamil_block = f"தமிழ்: *{tamil[0]}*"
    else:
        tamil_block = "தமிழ்:\n" + "\n".join(f"• {term}" for term in tamil)
    text = (template or TEMPLATE.read_text(encoding="utf-8")).format(
        heading=heading,
        english=english[:1].upper() + english[1:],
        tamil=tamil_block,
        source=SOURCE.format(license=license, url=url) if include_source else "",
        hashtag=hashtag,
    )
    return text.strip()
