# Third-party notices

The code of this project is licensed under GPL-3.0-or-later (see `LICENSE`). It uses the content and software below,
under their own licences. All of them allow use in a GPL-3.0 project.

## Content

| Source | Licence | How it is used |
|---|---|---|
| [Tamil Wiktionary](https://ta.wiktionary.org) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | Tamil equivalents. Each post credits "தமிழ் விக்சனரி (CC BY-SA 4.0)" and links to the entry. The page and revision IDs of every word are kept in the database. The cached pages are not part of the repository. |
| [wordfreq](https://github.com/rspeer/wordfreq) word lists | CC BY-SA 4.0 (data); see the package's notices | Only to choose common English words. The lists are not published. |

## Software

Versions are pinned in `uv.lock`. Licences as declared by each package.

| Package | Licence | Role |
|---|---|---|
| [neonize](https://github.com/krypton-byte/neonize) | Apache-2.0 | Python binding to WhatsApp |
| [whatsmeow](https://github.com/tulir/whatsmeow) (inside neonize's native library) | MPL-2.0 | WhatsApp protocol |
| [httpx](https://www.python-httpx.org) | BSD-3-Clause | Wiktionary API client |
| [wordfreq](https://github.com/rspeer/wordfreq) | Apache-2.0 (code) | English word frequencies |
| protobuf | BSD-3-Clause | Used by neonize |
| segno | BSD-3-Clause | QR code in the terminal |
| pillow | MIT-CMU | Used by neonize |
| requests, phonenumbers, ftfy, msgpack | Apache-2.0 | Dependencies |
| regex | Apache-2.0 AND CNRI-Python | Dependency of wordfreq |
| cryptography | Apache-2.0 OR BSD-3-Clause | Dependency |
| pycryptodome | BSD-2-Clause AND Unlicense AND MIT | Dependency of neonize |
| tqdm | MPL-2.0 AND MIT | Dependency |
| certifi | MPL-2.0 | CA certificates |
| anyio, beautifulsoup4, cffi (MIT-0), charset-normalizer, h11, langcodes, linkpreview, locate, python-magic, soupsieve, urllib3, wcwidth | MIT | Dependencies |
| httpcore, idna, pycparser | BSD-3-Clause | Dependencies |
| typing-extensions | PSF-2.0 | Dependency |

`locate` is labelled "Other/Proprietary" in its package metadata, but its licence file is the MIT licence.

Development only: pytest (MIT), ruff (MIT).
