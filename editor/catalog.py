"""The catalog's family table.

The catalog (it was the "design library") is the vocabulary every build
draws from. It has two halves the user browses by: Vibes (how something
looks and feels) and Patterns (how something is put together). Each entry
family is one filename prefix under INSTALL_ROOT/catalog/, except fonts,
which live in the workspace font library and join the catalog as cards.

serve.py (the /__catalog payload), caretaker.py (labels, which families are
indexed or rostered) and scripts/build-catalog-indexes.py (which indexes to
build) all read this table, so a family is added in one place.

No side effects on import: serve.py is sometimes imported twice.
"""

KINDS = (
    {"key": "vibe", "label": "Vibes",
     "description": "How a build looks and feels: era, surface, imagery, material, type, sound."},
    {"key": "pattern", "label": "Patterns",
     "description": "How a build is put together: page chassis, proven bundles, scene techniques."},
)

# prefix      - filename prefix under catalog/ (and the family id everywhere)
# label       - user-facing group name
# kind        - "vibe" or "pattern"
# consumer    - who reads entries of this family during a build
# index       - {"name", "id_key"} when scripts/build-catalog-indexes.py
#               builds docs/research/<name>-catalog.index.json from it
# roster      - listed in PROTOTYPE.md (hand-maintained roster)
# folder      - False when entries do not live in catalog/ (fonts)
# description - one line for the catalog page
FAMILIES = (
    {"prefix": "aesthetic", "label": "Aesthetics", "kind": "vibe",
     "consumer": "the /prototype skill", "index": None, "roster": True, "folder": True,
     "description": "Cultural/visual movement applied on top of a style - vaporwave, cottagecore, bauhaus, etc."},
    {"prefix": "style", "label": "Styles", "kind": "vibe",
     "consumer": "the /prototype skill", "index": None, "roster": True, "folder": True,
     "description": "Surface treatment - color, type, hairlines, shadows, radii."},
    {"prefix": "photo", "label": "Photography", "kind": "vibe",
     "consumer": "photography-orchestrator", "index": {"name": "photography", "id_key": "styleId"},
     "roster": False, "folder": True,
     "description": "Curated photography styles for raster-photo slots - editorial-fashion, street, documentary, "
                    "product, food, lifestyle, fine-art, conceptual, era-specific looks."},
    {"prefix": "illust", "label": "Illustration", "kind": "vibe",
     "consumer": "illustration-orchestrator", "index": {"name": "illustration", "id_key": "styleId"},
     "roster": False, "folder": True,
     "description": "Curated illustration styles for raster-foreground slots - 3D, flat-vector, hand-drawn, "
                    "anime, illustrative typography, abstract decoration, mid-century, surreal."},
    {"prefix": "material", "label": "Materials", "kind": "vibe",
     "consumer": "material-orchestrator", "index": {"name": "material", "id_key": "materialId"},
     "roster": False, "folder": True,
     "description": "Material taxonomy for the fidelity pass - glass, clay, chrome, holographic, paper, "
                    "film grain, risograph, glitch and more."},
    {"prefix": "shader", "label": "Illustrative shaders", "kind": "vibe",
     "consumer": "shader-orchestrator", "index": {"name": "shader", "id_key": "shaderId"},
     "roster": False, "folder": True,
     "description": "Stackable animated GLSL/WebGL layers (source, filter, unifier) for procedural "
                    "and generative slots."},
    {"prefix": "sound", "label": "Sound", "kind": "vibe",
     "consumer": "sound-orchestrator", "index": {"name": "sound", "id_key": "registerId"},
     "roster": False, "folder": True,
     "description": "Sound registers - UI feedback, ambient beds, narration and music moods."},
    {"prefix": "font", "label": "Fonts", "kind": "vibe",
     "consumer": "typography choice in every build (GET /__fonts)", "index": None,
     "roster": False, "folder": False,
     "description": "Your installed font families and font finds."},
    {"prefix": "shell", "label": "Shells", "kind": "pattern",
     "consumer": "the /prototype skill", "index": None, "roster": True, "folder": True,
     "description": "Page-level layout chassis - where things sit before any styling is applied."},
    {"prefix": "recipe", "label": "Recipes", "kind": "pattern",
     "consumer": "the /prototype skill", "index": None, "roster": True, "folder": True,
     "description": "Known-good (shell + style + aesthetic + voice) bundles for common briefs."},
    {"prefix": "motion", "label": "Motion scenes", "kind": "pattern",
     "consumer": "motion-studio-orchestrator", "index": {"name": "motion-scene", "id_key": "techniqueId"},
     "roster": False, "folder": True,
     "description": "Full-bleed video and motion-raster scene techniques - scroll-driven, pointer-driven, "
                    "ambient, scene choreography."},
)

BY_PREFIX = {f["prefix"]: f for f in FAMILIES}


def family(prefix):
    """The family row for a prefix, or None."""
    return BY_PREFIX.get(prefix)


def kind_of(prefix):
    """"vibe" or "pattern" for a family prefix; unknown prefixes count as vibes."""
    f = BY_PREFIX.get(prefix)
    return f["kind"] if f else "vibe"


def indexed(prefix):
    """True when the family gets a generated docs/research/<name>-catalog.index.json."""
    f = BY_PREFIX.get(prefix)
    return bool(f and f["index"])


def index_specs():
    """[{prefix, name, id_key, out}] for scripts/build-catalog-indexes.py."""
    out = []
    for f in FAMILIES:
        if f["index"]:
            out.append({"prefix": f["prefix"], "name": f["index"]["name"], "id_key": f["index"]["id_key"],
                        "out": "docs/research/%s-catalog.index.json" % f["index"]["name"]})
    return out


def folder_families():
    """Families whose entries are files in catalog/, in display order."""
    return [f for f in FAMILIES if f["folder"]]
