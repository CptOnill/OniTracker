#!/bin/sh
# Construit OniTracker.exe à la racine du dépôt (Linux, paquet gcc-mingw-w64-x86-64).
set -e
cd "$(dirname "$0")"
x86_64-w64-mingw32-windres OniTracker.rc -O coff -o /tmp/lanceur.o
x86_64-w64-mingw32-gcc -municode -mwindows -Os -s -Wall OniTracker.c /tmp/lanceur.o -o ../OniTracker.exe
