"""Subpixel photo scaling without zoompan's integer crop-coordinate steps."""


def photo_motion_filter(effect: str, frames: int) -> str:
    if effect not in {"zoom_in", "zoom_out"}:
        raise ValueError("Choose a zoom-in or zoom-out photo effect.")
    # perspective evaluates after incrementing its output counter (first on=1).
    fraction = f"min(max(on-1,0)/{max(1, frames - 1)},1)"
    zoom = f"(1+0.15*{fraction})" if effect == "zoom_in" else f"(1.15-0.15*{fraction})"
    left, right = f"W/2-W/2*{zoom}", f"W/2+W/2*{zoom}"
    top, bottom = f"H/2-H/2*{zoom}", f"H/2+H/2*{zoom}"
    # Full chroma resolution during interpolation; the encoder converts to 4:2:0.
    # Each frame is calculated from its index, so cached scenes are deterministic.
    return (f"format=yuv444p,perspective=x0='{left}':y0='{top}':x1='{right}':y1='{top}':"
            f"x2='{left}':y2='{bottom}':x3='{right}':y3='{bottom}':"
            "sense=destination:eval=frame:interpolation=cubic")
