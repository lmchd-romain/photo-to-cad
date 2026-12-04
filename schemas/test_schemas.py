"""python -m pytest schemas -q : les exemples respectent le schéma d'éclairage."""
import json
import os

import jsonschema

ICI = os.path.dirname(os.path.abspath(__file__))


def test_exemples_valides():
    schema = json.load(open(os.path.join(ICI, "eclairage.schema.json"), encoding="utf-8"))
    for ligne in open(os.path.join(ICI, "exemples", "poses_ps.jsonl"), encoding="utf-8"):
        jsonschema.validate(json.loads(ligne)["eclairage"], schema)


def test_source_inconnue_refusee():
    schema = json.load(open(os.path.join(ICI, "eclairage.schema.json"), encoding="utf-8"))
    mauvais = {"etat_seq": 1, "role": "ps", "sources": [{"id": "X9", "niveau": 1}], "stable": True, "ambiant": {"photo_noir": None}}
    try:
        jsonschema.validate(mauvais, schema)
        assert False
    except jsonschema.ValidationError:
        pass
