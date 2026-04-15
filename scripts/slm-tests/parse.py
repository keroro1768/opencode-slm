#!/usr/bin/env python3
"""Parse a captured Gemma AI Studio response. Called by live.sh.

Usage:
  parse.py text   <json>   → print concatenated non-thought text
  parse.py call   <json>   → print True / False (has functionCall)
  parse.py name   <json>   → print tool name (first functionCall)
  parse.py error  <json>   → print error.message if present
"""
import json, sys

mode, path = sys.argv[1], sys.argv[2]
d = json.load(open(path))
if mode == "error":
    print(d.get("error", {}).get("message", ""))
    sys.exit(0)
parts = d.get("candidates", [{}])[0].get("content", {}).get("parts", [])
if mode == "text":
    for p in parts:
        if not p.get("thought"):
            sys.stdout.write(p.get("text", ""))
elif mode == "call":
    print(any("functionCall" in p for p in parts))
elif mode == "name":
    for p in parts:
        if "functionCall" in p:
            print(p["functionCall"]["name"])
            break
