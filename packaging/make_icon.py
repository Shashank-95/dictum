"""
Draws the Dictum mark and writes the app icon and the menu bar icon.

  python packaging/make_icon.py out_dir

The mark is a letter D made of two parts: a text cursor (the upright, in
vermilion) and a single wave of sound leaving it (the bowl, in ink).
Geometry is defined on a 64-unit square and shared with the website's SVG.
"""
import os
import subprocess
import sys

from AppKit import (NSBezierPath, NSBitmapImageRep, NSColor, NSGraphicsContext,
                    NSDeviceRGBColorSpace, NSGradient, NSPNGFileType, NSShadow)
from Foundation import NSMakePoint, NSMakeRect, NSMakeSize

INK = (0.075, 0.071, 0.063)
VERMILION = (0.910, 0.271, 0.173)


def color(rgb, a=1.0):
    return NSColor.colorWithSRGBRed_green_blue_alpha_(rgb[0], rgb[1], rgb[2], a)


def mark(ox, oy, unit, cursor, wave):
    """Draw the mark with its 64-unit square at (ox, oy), `unit` points per unit."""
    u = lambda v: v * unit
    cursor.setFill()
    NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
        NSMakeRect(ox + u(15), oy + u(13), u(8), u(38)), u(4), u(4)).fill()
    arc = NSBezierPath.bezierPath()
    arc.setLineWidth_(u(8))
    arc.setLineCapStyle_(1)                                   # round
    arc.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_clockwise_(
        NSMakePoint(ox + u(30), oy + u(32)), u(17), 90.0, -90.0, True)
    wave.setStroke()
    arc.stroke()


def canvas(size):
    rep = NSBitmapImageRep.alloc().initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel_(
        None, size, size, 8, 4, True, False, NSDeviceRGBColorSpace, 0, 0)
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.setCurrentContext_(NSGraphicsContext.graphicsContextWithBitmapImageRep_(rep))
    return rep


def png(rep):
    NSGraphicsContext.restoreGraphicsState()
    return rep.representationUsingType_properties_(NSPNGFileType, None)


def app_icon(size):
    rep = canvas(size)
    s = float(size)
    inset = s * 0.098                                         # Apple's icon grid margin
    side = s - 2 * inset
    body = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
        NSMakeRect(inset, inset, side, side), side * 0.225, side * 0.225)
    NSGraphicsContext.saveGraphicsState()
    shadow = NSShadow.alloc().init()
    shadow.setShadowColor_(NSColor.colorWithSRGBRed_green_blue_alpha_(0, 0, 0, 0.22))
    shadow.setShadowBlurRadius_(s * 0.03)
    shadow.setShadowOffset_(NSMakeSize(0, -s * 0.012))
    shadow.set()
    NSColor.whiteColor().setFill()
    body.fill()
    NSGraphicsContext.restoreGraphicsState()
    NSGradient.alloc().initWithStartingColor_endingColor_(
        NSColor.colorWithSRGBRed_green_blue_alpha_(1.0, 0.998, 0.992, 1),
        NSColor.colorWithSRGBRed_green_blue_alpha_(0.925, 0.910, 0.878, 1),
    ).drawInBezierPath_angle_(body, -90)
    NSColor.colorWithSRGBRed_green_blue_alpha_(0, 0, 0, 0.08).setStroke()
    body.setLineWidth_(max(1.0, s / 512.0))
    body.stroke()
    unit = side * 0.68 / 64.0                                 # the mark fills 60% of the tile
    off = inset + (side - 64 * unit) / 2.0
    mark(off - unit * 1.0, off, unit, color(VERMILION), color(INK))
    return png(rep)


def menubar_icon(size):
    """One colour, transparent: macOS tints it to suit the menu bar."""
    rep = canvas(size)
    unit = size / 64.0
    mark(-unit, 0, unit, NSColor.blackColor(), NSColor.blackColor())
    return png(rep)


out = sys.argv[1]
iconset = os.path.join(out, "Dictum.iconset")
os.makedirs(iconset, exist_ok=True)
for base in (16, 32, 128, 256, 512):
    for scale in (1, 2):
        name = f"icon_{base}x{base}{'@2x' if scale == 2 else ''}.png"
        app_icon(base * scale).writeToFile_atomically_(os.path.join(iconset, name), True)
subprocess.run(["iconutil", "-c", "icns", iconset, "-o", os.path.join(out, "Dictum.icns")], check=True)
app_icon(1024).writeToFile_atomically_(os.path.join(out, "icon-1024.png"), True)
menubar_icon(44).writeToFile_atomically_(os.path.join(out, "menubar.png"), True)
print("icon written")
