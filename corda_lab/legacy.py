"""Read legacy Corda documents without rewriting user files."""

FORMAT = 'corda.configurazione'
PORT_OPTION = '--porta'
_DIRECTORIES = {'configurations': 'configurazioni', 'banks': 'banchi'}
_KEYS = {
    'ecc_tipo': 'excitation_type',
    'contatto_bassi': 'bass_contact',
    'contatto_acuti': 'treble_contact',
    'forza': 'force',
    'forma': 'shape',
    'dinamica': 'dynamics',
    'taglio': 'cutoff',
    'scala': 'scale',
    'corde': 'strings',
    'lunghezza': 'length',
    'tensione': 'tension',
    'rigidita': 'stiffness',
    'scordatura': 'detuning',
    'battuta_bassi': 'bass_position',
    'battuta_acuti': 'treble_position',
    'la4': 'a4',
    'perdite': 'losses',
    'perdite_acute': 'treble_losses',
    'rilascio': 'release',
    'senza_smorzatore': 'undamped_from',
    'simpatia': 'sympathetic',
    'tavola': 'soundboard',
    'mobilita': 'mobility',
    'q_tavola': 'board_q',
    'prima_risonanza': 'first_resonance',
    'spaziatura': 'spacing',
    'apertura': 'width',
    'variante': 'seed',
    'uniforma': 'leveling',
    'pendenza': 'tilt',
    'durata': 'duration',
}

_VALUES = {
    'martelletto': 'hammer',
    'plettro': 'pick',
    'impulso': 'impulse',
    'pianoforte': 'piano',
    'fissa': 'fixed',
    'si': 'yes',
    'chitarra': 'guitar',
    'nessuna': 'none',
}


def storage(root, name):
    """Continue using an existing legacy directory on upgraded installs."""
    old = root / _DIRECTORIES[name]
    return old if old.is_dir() and not (root / name).exists() else root / name


def normalize(parameters):
    """Reject ambiguous records instead of dropping a conflicting value."""
    if not isinstance(parameters, dict):
        raise ValueError('Invalid parameters')
    result = {}
    for key, value in parameters.items():
        name = _KEYS.get(key, key)
        if name in result:
            raise ValueError('Duplicate parameter: ' + name)
        if isinstance(value, str):
            value = _VALUES.get(value, value)
        result[name] = value
    return result
