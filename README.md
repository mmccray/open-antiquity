# Open Antiquity

Open data for studying the ancient world and its languages. The collection is not tied to any one language or application. It currently contains 3D models of animals, body parts, landscapes, and everyday objects from the ancient Near East. Later releases can add maps, dictionaries, and other packs.

## Download

The first release, [models-v1](https://github.com/mmccray/open-antiquity/releases/tag/models-v1), contains 55 models in USDZ format, grouped into Animals, Body Parts, Landscapes, and Objects. The model files are stored as release assets, not in git.

Open the release and download individual files under Assets, or download a model with curl:

```sh
BASE=https://github.com/mmccray/open-antiquity/releases/download/models-v1
curl -fLO "$BASE/manifest.json"
curl -fLO "$BASE/lion.usdz"
```

To download every model in the release:

```sh
gh release download models-v1 --repo mmccray/open-antiquity --pattern '*.usdz'
```

Check each downloaded model against the SHA-256 value in the manifest.

## Manifest

`manifest.tsv` is a UTF-8, tab-separated file with a header row and one row per model. `manifest.json` contains the same records in a `models` array, along with a `version` and a `packs` list giving each pack's `id`, `title`, `count`, and total `size` in bytes.

| Column | Meaning |
|---|---|
| `slug` | Unique identifier for the model |
| `pack` | Pack the model belongs to |
| `strongs` | Dictionary concordance number for the associated word (currently Hebrew Strong's numbers) |
| `lemmas` | Dictionary form of the associated word |
| `file` | Model filename |
| `title` | Display name |
| `url` | Download location: a relative filename appended to the release download URL, or a full HTTP(S) URL |
| `sha256` | Lowercase SHA-256 checksum of the file |
| `size` | File size in bytes |
| `author` | Creator or creators |
| `license` | License for that model |
| `source_url` | Original source link or links, separated by spaces, or a note identifying an original contribution |

For `models-v1`, the download URL of a relative entry is:

```text
https://github.com/mmccray/open-antiquity/releases/download/models-v1/<url>
```

## Licenses

There is no single license for everything in this repository. Each asset keeps its own license, such as CC BY 4.0, CC BY-SA, or CC0 1.0. Adapted assets retain the license of their source material. Our original contributions, including this README and the manifests, are available under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

The first release uses CC BY 4.0 and CC0 1.0. See [ATTRIBUTION.md](ATTRIBUTION.md) for credits, source links, and a description of changes, and [LICENSES.txt](LICENSES.txt) for the per-model license list.
