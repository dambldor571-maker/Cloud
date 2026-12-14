"""Patria 6x6 (XA-300) - single source of truth for dimensions (metres).

Axes: X = vehicle's left, Y = up, Z = forward.  Origin on the ground under
the middle of the hull length (stern plate .. prow edge, stern boxes excluded).

Values marked [official] come from Patria brochures / the Latvian army data
sheet.  Everything else is measured from photographs (stage 1 camera fit) and
carries the tolerance given in the specification.
"""

P = dict(
    # --- overall -------------------------------------------------------
    L=7.49,            # [official] hull length, stern plate to prow edge
    W=2.89,            # [official] max width (hull at belt line)
    roof_y=2.45,       # roof plate (photo estimate); 2.56 [official] is over roof fittings
    clearance=0.42,    # [official]
    # --- running gear --------------------------------------------------
    track=2.50,        # [official]
    tyre_d=1.26,       # 14.00R20 [official size]
    tyre_w=0.375,
    axle_y=0.60,       # loaded radius
    z_ax=(1.70, -0.22, -2.23),   # axle stations (photo fit, +-0.08)
    hub_x=1.36,        # hub cap face
    # --- hull cross-section (troop compartment) ------------------------
    hw_roof=1.375,      # half width at roof edge (side plates lean in)
    y_belt=1.48,       # lower edge of the upper side plate
    x_low=0.62,        # half width of the lower hull between the wheels
    y_low=0.50,        # lower hull chine height
    # --- cab / nose ----------------------------------------------------
    z_t=2.00,          # station where the cab starts to taper (door rear edge)
    x_rb=1.05, d_rb=0.32,                # roof front edge, d_rb behind windscreen top
    x_wt=0.92, z_wt=2.80, y_wt=2.31,     # windscreen top corner (below the roof brow)
    x_wb=0.94, z_wb=3.08, y_wb=1.96,     # windscreen bottom corner
    x_k=1.12, y_k=1.60,                  # prow edge end ("knuckle"), z = +L/2
    x_g=1.05, y_g=0.88, dz_g=0.75,       # lower glacis foot, behind the prow
    y_s=1.08, x_s1=1.12, dz_s1=0.80,     # cab skirt lower edge, front corner
    dz_s0=0.78,                          # skirt rear corner ahead of axle 1
    # --- between-axle side boxes ---------------------------------------
    sb_top=1.20, sb_bot=0.50, sb_y=0.85, sb_inset=0.10,
    # --- stern ---------------------------------------------------------
    door_hw=0.565, door_y0=0.93, door_y1=2.37,
    # --- photo landmarks only (swim kit: stern boxes, propellers; NOT modelled)
    box_d=0.75, box_xi=0.69, box_y0=1.43, box_y1=2.42, box_ch=0.22,
    prop_x=1.16, prop_y=1.05, prop_dz=0.67,
    # --- reserved weapon-station seat (turret itself not modelled yet) ---
    tur_x=-0.10, tur_z=0.85, tur_r=0.55, tur_ring_h=0.04,
)
