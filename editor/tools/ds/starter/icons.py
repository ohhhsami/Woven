# Icon sources for the component starter, lifted from the inline SVGs the
# document template draws (gallery.html, shells, templates). Two sets:
#   outline - 24px stroke icons, drawn by the icon block with stroke=currentColor
#   solid   - filled glyphs (semantic discs with a white knockout), fill=currentColor
# The icon loader strips fill="..." from bodies, so knockouts use stroke="#fff"
# or style="fill:#fff".

OUTLINE = {
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "minus": '<path d="M5 12h14"/>',
    "check": '<path d="M20 6L9 17l-5-5"/>',
    "close": '<path d="M18 6L6 18M6 6l12 12"/>',
    "chevron-down": '<path d="M6 9l6 6 6-6"/>',
    "chevron-up": '<path d="M6 15l6-6 6 6"/>',
    "chevron-left": '<path d="M15 6l-6 6 6 6"/>',
    "chevron-right": '<path d="M9 6l6 6-6 6"/>',
    "arrow-left": '<path d="M19 12H5M12 19l-7-7 7-7"/>',
    "arrow-right": '<path d="M5 12h14M13 6l6 6-6 6"/>',
    "arrow-up": '<path d="M12 19V5M5 12l7-7 7 7"/>',
    "arrow-down": '<path d="M12 5v14M19 12l-7 7-7-7"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/>',
    "calendar": '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "eye": '<path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7-11-7-11-7z"/><circle cx="12" cy="12" r="3"/>',
    "upload": '<path d="M12 16V4M7 9l5-5 5 5M5 20h14"/>',
    "download": '<path d="M12 4v12M7 11l5 5 5-5M5 20h14"/>',
    "trash": '<path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6"/>',
    "edit": '<path d="M11 4H4v16h16v-7"/><path d="M18.5 2.5a2.1 2.1 0 013 3L12 15l-4 1 1-4z"/>',
    "reply": '<path d="M9 14L4 9l5-5M4 9h11a5 5 0 015 5v3"/>',
    "sort": '<path d="M7 9l5-4 5 4M7 15l5 4 5-4"/>',
    "more": '<circle cx="5" cy="12" r="1.4"/><circle cx="12" cy="12" r="1.4"/><circle cx="19" cy="12" r="1.4"/>',
    "menu": '<path d="M4 7h16M4 12h16M4 17h16"/>',
    "list": '<path d="M3 7h18M3 12h18M3 17h18"/>',
    "grid": '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/>'
            '<rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
    "panel": '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M9 3v18"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 00.33 1.82l.06.06a2 2 0 11-2.83 2.83l-.06-.06a1.65 1.65 0 00-1.82-.33 1.65 1.65 0 00-1 1.51V21a2 2 0 11-4 0v-.09a1.65 1.65 0 00-1-1.51 1.65 1.65 0 00-1.82.33l-.06.06a2 2 0 11-2.83-2.83l.06-.06a1.65 1.65 0 00.33-1.82 1.65 1.65 0 00-1.51-1H3a2 2 0 110-4h.09a1.65 1.65 0 001.51-1 1.65 1.65 0 00-.33-1.82l-.06-.06a2 2 0 112.83-2.83l.06.06a1.65 1.65 0 001.82.33H9a1.65 1.65 0 001-1.51V3a2 2 0 114 0v.09a1.65 1.65 0 001 1.51 1.65 1.65 0 001.82-.33l.06-.06a2 2 0 112.83 2.83l-.06.06a1.65 1.65 0 00-.33 1.82V9a1.65 1.65 0 001.51 1H21a2 2 0 110 4h-.09a1.65 1.65 0 00-1.51 1z"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 4-6 8-6s8 2 8 6"/>',
    "users": '<circle cx="9" cy="8" r="3"/><path d="M3 20c0-3.3 2.7-5 6-5s6 1.7 6 5"/><path d="M16 5.2a3 3 0 0 1 0 5.6M21 20c0-2.6-1.6-4.2-4-4.7"/>',
    "home": '<path d="M3 11l9-8 9 8"/><path d="M5 10v10h5v-6h4v6h5V10"/>',
    "link": '<path d="M10 13a5 5 0 0 0 7 0l2-2a5 5 0 0 0-7-7l-1 1"/><path d="M14 11a5 5 0 0 0-7 0l-2 2a5 5 0 0 0 7 7l1-1"/>',
    "tag": '<path d="M3 7v4.6a2 2 0 0 0 .6 1.4l7.4 7.4a2 2 0 0 0 2.8 0l4.6-4.6a2 2 0 0 0 0-2.8L11 5.6A2 2 0 0 0 9.6 5H5a2 2 0 0 0-2 2z"/><path d="M7.5 7.5h.01"/>',
    "layers": '<path d="M12 3l9 5-9 5-9-5z"/><path d="M3 13l9 5 9-5"/>',
    "file": '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 8h6M9 12h6M9 16h4"/>',
    "logout": '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9"/>',
    "paperclip": '<path d="M21.4 11.1l-9.2 9.2a6 6 0 01-8.5-8.5l9.2-9.2a4 4 0 015.7 5.7l-9.2 9.2a2 2 0 01-2.8-2.8l8.5-8.5"/>',
    "bell": '<path d="M18 8a6 6 0 00-12 0c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.7 21a2 2 0 01-3.4 0"/>',
    "mail": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>',
    "star": '<path d="M12 3l2.8 5.7 6.2.9-4.5 4.4 1 6.2L12 17.3 6.5 20.2l1-6.2L3 9.6l6.2-.9z"/>',
    "chart": '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
    "lock": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 018 0v4"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 010 18M12 3a14 14 0 000 18"/>',
    "building": '<path d="M3 21h18M5 21V7l7-4 7 4v14M9 10h1M14 10h1M9 14h1M14 14h1M9 18h1M14 18h1"/>',
    "question": '<path d="M9.1 9a3 3 0 015.8 1c0 2-3 3-3 3M12 17h.01"/>',
    "info-mark": '<path d="M12 11v5.4M12 7.6h.01"/>',
    "discard": '<path d="M9 4.5h6v2a1 1 0 0 1-1 1h-4a1 1 0 0 1-1-1z"/><path d="M15 5.5h2a1 1 0 0 1 1 1v4.5"/><path d="M9 5.5H7a1 1 0 0 0-1 1V19a1 1 0 0 0 1 1h5.5"/><path d="M19.4 13.4a1.6 1.6 0 0 1 2.25 2.25l-4.55 4.55-3 .6.6-3z"/>',
    "unavailable": '<path d="M14 3.5H8a2 2 0 0 0-2 2v6h12V8.5z"/><path d="M14 3.5v5h5"/><path d="M6 11.5v7a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2v-7" stroke-dasharray="3 2.5"/>',
    # document toolbar (templates/document.html)
    "bold": '<path d="M7 5h6a3.5 3.5 0 010 7H7z"/><path d="M7 12h7a3.5 3.5 0 010 7H7z"/>',
    "italic": '<path d="M19 5h-7M14 19H7M15 5l-5 14"/>',
    "underline": '<path d="M7 4v7a5 5 0 0010 0V4"/><path d="M5 20h14"/>',
    "bullets": '<circle cx="5" cy="7" r="1.3"/><circle cx="5" cy="12" r="1.3"/><circle cx="5" cy="17" r="1.3"/><path d="M10 7h10M10 12h10M10 17h10"/>',
    "quote": '<path d="M7 7H4v5h3l-1.5 4M16 7h-3v5h3l-1.5 4"/>',
    # storefront and mobile samples (templates/ecommerce.html, mobile-home.html)
    "cart": '<path d="M3 4h2l2.4 12.3a1 1 0 0 0 1 .7h8.7a1 1 0 0 0 1-.8L21 8H6"/><circle cx="9" cy="20" r="1.4"/><circle cx="18" cy="20" r="1.4"/>',
    "card": '<rect x="3" y="6" width="18" height="13" rx="2"/><path d="M3 10h18"/>',
    "send": '<path d="M7 17L17 7"/><path d="M9 7h8v8"/>',
    "trend": '<path d="M3 3v18h18"/><path d="M7 14l4-4 3 3 5-6"/>',
}

SOLID = {
    # status / alert / toast discs - names match the tone values
    "success": '<circle cx="12" cy="12" r="10"/><path d="M16.5 9.3 11 14.8l-3-3" fill="none" stroke="#fff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>',
    "attention": '<path d="M10.9 3.6a1.3 1.3 0 0 1 2.2 0l8.1 14a1.3 1.3 0 0 1-1.1 1.9H3.9a1.3 1.3 0 0 1-1.1-1.9z"/><path d="M12 9.2v4.2M12 16.4h.01" fill="none" stroke="#fff" stroke-width="1.8" stroke-linecap="round"/>',
    "error": '<circle cx="12" cy="12" r="10"/><path d="M12 7v5.2M12 16.3h.01" fill="none" stroke="#fff" stroke-width="1.8" stroke-linecap="round"/>',
    "info": '<circle cx="12" cy="12" r="10"/><path d="M12 11v5M12 7.8h.01" fill="none" stroke="#fff" stroke-width="1.8" stroke-linecap="round"/>',
    "disabled": '<circle cx="12" cy="12" r="10"/><path d="M9 9l6 6M15 9l-6 6" fill="none" stroke="#fff" stroke-width="1.8" stroke-linecap="round"/>',
    # modal feedback glyphs
    "warn": '<path d="M10.9 3.1a1.3 1.3 0 0 1 2.2 0l8.5 14.7a1.3 1.3 0 0 1-1.1 1.95H3.5a1.3 1.3 0 0 1-1.1-1.95z"/><path d="M12 9v4.6M12 16.7h.01" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round"/>',
    "trash": '<path d="M9.5 2.5h5a1 1 0 0 1 1 1V5h-7V3.5a1 1 0 0 1 1-1z"/><path d="M4 6.1h16v2H4z"/><path d="M6.2 9.4h11.6l-.82 11.1a1.7 1.7 0 0 1-1.7 1.5H8.72a1.7 1.7 0 0 1-1.7-1.5z"/>',
    # empty-state glyphs - names match the empty-state kinds
    "nodata": '<path d="M12 2.2 3.4 6.4 12 10.6l8.6-4.2z"/><path d="M2.6 7.8v8.5a1 1 0 0 0 .56.9L11 21.4v-9.55z"/><path d="M13 11.85v9.55l7.84-3.9a1 1 0 0 0 .56-.9V7.8z" opacity=".82"/>',
    "noresults": '<path d="M10.5 3a7.5 7.5 0 1 0 4.55 13.46l4.74 4.75a1.1 1.1 0 0 0 1.56-1.56l-4.75-4.74A7.5 7.5 0 0 0 10.5 3m0 2.6a4.9 4.9 0 1 1 0 9.8 4.9 4.9 0 0 1 0-9.8z"/>',
    "noaccess": '<path d="M12 2.2 4.6 5.05a1 1 0 0 0-.64.93v5.1c0 4.4 3.06 8.02 7.46 9.5a1.8 1.8 0 0 0 1.16 0c4.4-1.48 7.46-5.1 7.46-9.5v-5.1a1 1 0 0 0-.64-.93z"/><path d="M14.1 10.5V9.3a2.1 2.1 0 0 0-4.2 0v1.2a1 1 0 0 0-.9 1v3a1 1 0 0 0 1 1h3.9a1 1 0 0 0 1-1v-3a1 1 0 0 0-.9-1zm-1.5 0h-1.2V9.3a.6.6 0 0 1 1.2 0z" style="fill:#fff"/>',
    # data-grid legend glyph (gallery.html, Legend)
    "signal": '<path d="M2 8a15 15 0 0120 0l-2 2a12 12 0 00-16 0z"/><path d="M6 12a9 9 0 0112 0l-2 2a6 6 0 00-8 0z"/><circle cx="12" cy="18" r="2"/>',
}


def all_names():
    return sorted(set(OUTLINE) | set(SOLID))
