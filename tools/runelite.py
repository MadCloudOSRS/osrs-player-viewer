"""Finds what RuneLite's own libraries know: the names of items and animations, and how to draw an icon."""
import os
import re
import subprocess
from pathlib import Path

GRADLE = Path.home() / ".gradle/caches/modules-2/files-2.1"


def library(name):
    """The newest copy of a Java library ("group/name") that building a RuneLite plugin left on this computer."""
    jars = sorted((j for j in (GRADLE / name).rglob("*.jar") if "sources" not in j.name), key=os.path.getmtime)
    if not jars:
        raise FileNotFoundError(f"no jar in {GRADLE / name}: build a RuneLite plugin once")
    return jars[-1]


def constants(kind):
    """RuneLite's own names by number: "AnimationID" or "ItemID"."""
    jar = library("net.runelite/runelite-api")
    done = subprocess.run(["javap", "-constants", "-cp", jar, f"net.runelite.api.gameval.{kind}"],
                          capture_output=True, text=True, check=True)
    names = {int(i): name for name, i in re.findall(r"int (\w+) = (\d+);", done.stdout)}
    if not names:
        raise ValueError(f"no {kind} names in {jar}")
    return names
