#!/usr/bin/env python3
"""Patch Liquid Glass so its top bar cannot collapse to a few pixels.

A profile switch can re-layout the shell panel while its buttons are briefly
gone. Liquid Glass then measures a 2 px panel, writes that height inline and
keeps it, which shrinks the whole bar and clips the clock and status icons.

The patch:
  * measures the bar with the panel's inline style fully cleared,
  * never goes below a 24 px content height, and
  * re-measures 1.5 s after the glass is (re)created.

Usage: liquid-glass-topbar-height.py ~/.local/share/gnome-shell/extensions/liquid-glass@thinkingcoding1231.gmail.com
"""
import os
import sys

MEASURE_OLD = """            // Measure the theme's height with all of our styles removed.
            for (const [actor, original] of [...this._savedStyles, ...this._childrenStyles])
                actor.set_style(own(original));
            const themeHeight = panel.get_theme_node().get_height();
            const baseHeight = themeHeight > 0 ? themeHeight : panel.get_preferred_height(-1)[1];"""

MEASURE_NEW = """            // Measure the theme's height with all of our styles removed. The panel's own
            // inline style may hold a bad height left by an interrupted re-layout, so
            // clear it completely instead of restoring the saved copy.
            for (const [actor, original] of [...this._savedStyles, ...this._childrenStyles])
                actor.set_style(actor === panel ? null : own(original));
            const themeHeight = panel.get_theme_node().get_height();
            const measuredHeight = themeHeight > 0 ? themeHeight : panel.get_preferred_height(-1)[1];
            // A panel caught mid profile switch can measure a couple of pixels; never
            // let that collapse the bar permanently.
            const baseHeight = Math.max(measuredHeight, 24);"""

CREATE_OLD = """        this._panelStyleId = panel.connect('style-changed', () => this._applyLayout());
        this._applyLayout();
        this._connectBoxSignals();"""

CREATE_NEW = """        this._panelStyleId = panel.connect('style-changed', () => this._applyLayout());
        this._applyLayout();
        // A profile switch can empty the panel just as the layout is measured, so
        // measure once more after everything has settled.
        if (this._reapplyId)
            GLib.source_remove(this._reapplyId);
        this._reapplyId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 1500, () => {
            this._reapplyId = 0;
            if (!this._glass)
                return GLib.SOURCE_REMOVE;
            this._lastKey = '';
            this._applyLayout();
            this._sync();
            return GLib.SOURCE_REMOVE;
        });
        this._connectBoxSignals();"""

REMOVE_OLD = """    _remove() {
        stopStageLoop(this._frameSignalSlot, this._frameSlot);
        this._text.clear();"""

REMOVE_NEW = """    _remove() {
        stopStageLoop(this._frameSignalSlot, this._frameSlot);
        if (this._reapplyId) {
            GLib.source_remove(this._reapplyId);
            this._reapplyId = 0;
        }
        this._text.clear();"""


def main():
    if len(sys.argv) != 2:
        print("usage: liquid-glass-topbar-height.py EXTENSION_DIR")
        return 2
    path = os.path.join(sys.argv[1], "dist", "topBarManager.js")
    if not os.path.isfile(path):
        print("  ! topBarManager.js not found - skipping")
        return 0

    with open(path) as f:
        text = f.read()

    if "measuredHeight" in text:
        print("  already patched")
        return 0

    for old, new, label in (
        (MEASURE_OLD, MEASURE_NEW, "height measurement"),
        (CREATE_OLD, CREATE_NEW, "delayed re-measure"),
        (REMOVE_OLD, REMOVE_NEW, "timeout cleanup"),
    ):
        if old not in text:
            print("  ! pattern not found: " + label + " - skipping patch")
            return 1
        text = text.replace(old, new, 1)

    with open(path, "w") as f:
        f.write(text)
    print("  patched top bar height guard")
    return 0


if __name__ == "__main__":
    sys.exit(main())
