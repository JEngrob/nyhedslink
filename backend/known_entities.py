"""Database of known Danish organizations and their official websites."""

# Known Danish organizations, events, companies with official URLs
KNOWN_ENTITIES = {
    # National organizations
    "danmarks indsamling": "https://www.danmarksindsamling.dk",
    "dansk folkehjælp": "https://www.dansfolkehjaelp.dk",
    "dansk flygtningehjælp": "https://www.flygtning.dk",
    "røde kors": "https://www.rodekors.dk",
    "red barnet": "https://www.redbarnet.dk",

    # Sports & Events
    "royal run": "https://www.royalrun.dk",
    "dgi": "https://www.dgi.dk",
    "danmarks idræts-forbund": "https://www.dif.dk",
    "parkrun": "https://www.parkrun.dk",

    # Companies
    "postnord": "https://www.postnord.dk",
    "post nord": "https://www.postnord.dk",
    "lauritz.com": "https://www.lauritz.com",
    "lauritz": "https://www.lauritz.com",
    "dk company": "https://www.dk-company.com",

    # Government & Authorities
    "miljøstyrelsen": "https://www.mst.dk",
    "styrelsen for patientsikkerhed": "https://www.stps.dk",
    "sundhedsstyrelsen": "https://www.sst.dk",
    "region midtjylland": "https://www.rm.dk",
    "danske regioner": "https://www.regioner.dk",
    "kl": "https://www.kl.dk",
    "kommunernes landsforening": "https://www.kl.dk",

    # Cultural institutions
    "det kongelige teater": "https://www.kglteater.dk",
    "nationalmuseet": "https://www.natmus.dk",
    "statens museum for kunst": "https://www.smk.dk",

    # Education
    "uddannelseszoom": "https://www.ug.dk",
    "styrelsen for undervisning og kvalitet": "https://www.stukuvm.dk",

    # Energy & Environment
    "energistyrelsen": "https://www.ens.dk",
    "naturstyrelsen": "https://www.nst.dk",

    # Social services
    "ældre sagen": "https://www.aeldresagen.dk",
    "socialstyrelsen": "https://www.socialstyrelsen.dk",
}

def get_known_entity_url(entity_name: str) -> str:
    """
    Look up known entity URL from database.

    Args:
        entity_name: Entity name (case insensitive)

    Returns:
        Official URL if known, None otherwise
    """
    normalized = entity_name.lower().strip()

    # Direct match
    if normalized in KNOWN_ENTITIES:
        return KNOWN_ENTITIES[normalized]

    # Partial match (e.g., "Danmarks Indsamling 2026" -> "danmarks indsamling")
    for known_key, url in KNOWN_ENTITIES.items():
        if known_key in normalized or normalized in known_key:
            return url

    return None


def construct_likely_url(entity_name: str) -> str:
    """
    Construct likely .dk URL based on entity name.

    For Danish organizations, most follow pattern: [name].dk

    Args:
        entity_name: Entity name

    Returns:
        Constructed URL (should be verified with HTTP check)
    """
    normalized = entity_name.lower().strip()

    # Remove common words
    remove_words = [
        "den", "det", "danske", "danmark", "danmarks",
        "forening", "organisation", "styrelsen", "for",
        "officiel", "hjemmeside", "website", "side"
    ]

    words = normalized.split()
    filtered_words = [w for w in words if w not in remove_words]

    # Join remaining words
    domain_name = "".join(filtered_words)

    # Replace Danish characters
    replacements = {
        'å': 'aa', 'æ': 'ae', 'ø': 'oe',
        ' ': '', '-': '', '.': '', ',': '',
        "'": '', '"': '', '!': '', '?': ''
    }
    for old, new in replacements.items():
        domain_name = domain_name.replace(old, new)

    # Remove any remaining non-alphanumeric
    import re
    domain_name = re.sub(r'[^a-z0-9]', '', domain_name)

    if len(domain_name) < 3:
        return None

    return f"https://www.{domain_name}.dk"
