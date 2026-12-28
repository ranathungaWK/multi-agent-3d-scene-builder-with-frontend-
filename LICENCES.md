# Licences of every model and tool

## Models

All models have open weights and are called through OpenRouter. The program refuses every model that is not in this list
(`src/scene_builder/model_client/allowed_models.py`).

| Model | Used for | Weights | Licence |
|---|---|---|---|
| `qwen/qwen4-35b-a3b` | Supervisor, planner, assembler, prompt auditor | Hugging Face, organisation `Qwen` | Apache-2.0 (as reported by [VentureBeat](https://venturebeat.com/technology/qwen4-35b-a3b-stuns-a-small-fast-cheap-apache-2-0-open-weights-model-that-can-run-locally-on-standard-laptops) and others; model card not opened directly) |
| `qwen/qwen3.8-27b` | CAD modeller, organic modeller, visual critic, single-model setup | Hugging Face, organisation `Qwen` | Apache-2.0 (licence file in the Qwen repository on GitHub) |
| `qwen/qwen3.6-35b-a3b` | Backup when the others keep failing | Hugging Face, organisation `Qwen` | Apache-2.0 (licence file in the Qwen repository on GitHub) |

## Images

No input images and no 3D models from others are used. Every image in this repository is drawn by the program itself.

The design note uses the font Google Sans Flex (SIL OFL 1.1), copied to `docs/fonts/`.

## Programs

| Tool | Used for | Licence |
|---|---|---|
| Python 3.12 | Language | PSF-2.0 |
| uv | Installs packages | Apache-2.0 or MIT |
| bubblewrap | Sandbox on Linux | LGPL-2.0-or-later |
| Docker Engine (Moby) | Sandbox on macOS and Windows | Apache-2.0 (the Docker Desktop app around it has its own terms) |
| Ubuntu 24.04 image | Base of the Docker sandbox | Open-source packages, each with its own licence |
| SQLite | Saved progress | Public domain |

## Python packages used directly

| Package | Used for | Licence |
|---|---|---|
| build123d | Exact shapes in AI-written code | Apache-2.0 |
| manifold3d | Joining objects, natural shapes | Apache-2.0 |
| trimesh | Measuring meshes, STL files | MIT |
| embreex | Rays for images, holes and wall thickness | BSD-2-Clause |
| numpy, scipy | Calculations | BSD-3-Clause |
| pillow | Writing images | MIT-CMU |
| pydantic | Checking the replies of the models | MIT |
| httpx | Calls to OpenRouter | BSD-3-Clause |
| PyYAML, networkx, rtree | Lists of prompts, helpers of trimesh | MIT, BSD-3-Clause, MIT |
| fastapi, uvicorn | Local web server of the app | MIT, BSD-3-Clause |

## In the web pages

| Library | Used for | Licence |
|---|---|---|
| Figtree (font, npm package `@fontsource-variable/figtree` 6.0.0) | The text of the app. Copied to `src/scene_builder/web/static/fonts/` | SIL OFL 1.1 |
| three.js 0.187.0 | The 3D view. Copied to `src/scene_builder/web/static/vendor/` | MIT |

The pages use the fonts of your computer. The look follows advice from
[taste-skill](https://github.com/Leonxlnx/taste-skill) (MIT). None of its files are included.

Only for development: playwright (Apache-2.0), Chromium for the browser tests (BSD-3-Clause and others), pytest (MIT), pytest-xdist (MIT), hypothesis (MPL-2.0), ruff (MIT), mypy (MIT),
import-linter (BSD-2-Clause), pip-audit (Apache-2.0).

## Every installed package

Made with `uv run python scripts/list_licences.py`.

| Package | Version | Licence |
|---|---|---|
| annotated-doc | 0.0.7 | MIT |
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| anytree | 2.13.0 | Apache-2.0 |
| asttokens | 3.0.2 | Apache 2.0 |
| bd_materials | 0.2.6 | Apache-2.0 |
| build123d | 0.15.0 | Apache Software License |
| certifi | 2026.11.20 | Mozilla Public License 2.0 (MPL 2.0) |
| charset-normalizer | 3.5.3 | MIT |
| click | 8.5.1 | BSD-3-Clause |
| dataclasses-json | 0.6.7 | MIT License |
| Deprecated | 3.0.1 | MIT |
| embreex | 4.4.0.post1 | Copyright (c) 2015, Anthony Scopatz |
| executing | 2.3.0 | MIT License |
| ezdxf | 1.4.5 | MIT License |
| fastapi | 0.168.5 | MIT |
| fonttools | 4.69.1 | MIT |
| h11 | 0.16.0 | MIT License |
| httpcore | 1.0.9 | BSD-3-Clause |
| httpx | 0.29.0 | BSD-3-Clause |
| idna | 3.22 | BSD-3-Clause |
| ipython | 9.19.1 | BSD-3-Clause |
| ipython_pygments_lexers | 1.2.0 | BSD-3-Clause |
| jedi | 0.20.2 | MIT License |
| lib3mf | 2.5.0 | BSD License |
| manifold3d | 4.0.0 | Apache Software License |
| marshmallow | 3.26.2 | MIT License |
| matplotlib-inline | 0.2.2 | BSD-3-Clause |
| mypy_extensions | 1.2.0 | MIT |
| nanocct | 8.0.2.2 | Apache-2.0 AND LGPL-2.1-only WITH OCCT-exception-1.0 AND Unicode-3.0 AND dtoa AND LicenseRef-FlexLexer AND MIT AND LicenseRef-Khronos-khrplatform AND Bitstream-Vera AND FTL AND FreeImage AND Zlib AND libpng-2.0 AND libpng-1.6.35 AND LicenseRef-IJG-libjpeg-10 AND libtiff AND BSD-2-Clause AND BSD-3-Clause AND HPND-sell-variant AND LicenseRef-libpng-1.6.34 AND bzip2-1.0.6 AND LicenseRef-libuuid |
| networkx | 3.7 | BSD-3-Clause |
| numpy | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| ocp_gordon | 0.4.0 | Apache-2.0 |
| ocpsvg | 0.8.0 | see package |
| opentelemetry-api | 1.46.2 | Apache-2.0 |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause |
| parso | 0.8.8 | MIT License |
| pexpect | 4.9.0 | ISC License (ISCL) |
| pillow | 13.0.0 | MIT-CMU |
| platformdirs | 4.16.0 | MIT |
| prompt_toolkit | 3.0.53 | BSD License |
| psutil | 7.2.2 | BSD-3-Clause |
| ptyprocess | 0.7.0 | ISC License (ISCL) |
| pure_eval | 0.2.4 | MIT License |
| pydantic | 2.14.4 | MIT |
| pydantic_core | 2.50.5 | MIT |
| pygltflib | 1.16.5 | MIT License |
| Pygments | 2.21.1 | BSD-2-Clause |
| pyparsing | 3.3.4 | MIT |
| PyYAML | 6.0.5 | MIT License |
| requests | 2.34.2 | Apache Software License |
| rtree | 1.4.1 | MIT |
| scipy | 1.18.1 | BSD License |
| stack-data | 0.6.3 | MIT License |
| starlette | 1.11.2 | BSD-3-Clause |
| svgelements | 1.9.6 | MIT License |
| svgpathtools | 1.8.0 | MIT License |
| svgwrite | 1.4.3 | MIT License |
| threejs-materials | 1.2.5 | Apache-2.0 |
| traitlets | 5.16.1 | BSD License |
| trianglesolver | 1.2 | MIT License |
| trimesh | 5.2.6 | MIT License |
| typing_extensions | 4.16.0 | PSF-2.0 |
| typing-inspect | 0.9.0 | MIT License |
| typing-inspection | 0.4.5 | MIT |
| urllib3 | 2.8.1 | MIT |
| uvicorn | 0.58.0 | BSD-3-Clause |
| wcwidth | 0.9.6 | MIT License |
| webcolors | 24.8.0 | BSD License |
| wrapt | 2.5.2 | BSD-2-Clause |
