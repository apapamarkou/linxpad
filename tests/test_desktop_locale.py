# Feature: linxpad-review-fixes-round-2, Property 5: Localized name selection
# **Validates: Requirements 8.1, 8.2, 8.3**
import os
import re
from unittest.mock import patch

from hypothesis import given, settings
from hypothesis import strategies as st

from linxpad.services.desktop import DesktopScanner
from linxpad.services.icons import IconResolver

_ICONS = IconResolver()
_LOCALE_VARS = ("LC_ALL", "LC_MESSAGES", "LANG")
_LOCALE_RE = re.compile(r"^([^_.@]+)(?:_([^.@]+))?(?:\.[^@]*)?(?:@(.+))?$")


def reference_keys(locale: str) -> list[str]:
    if locale in ("", "C", "POSIX"):
        return []
    m = _LOCALE_RE.match(locale)
    if not m or m.group(1) in ("C", "POSIX"):
        return []
    lang, country, mod = m.groups()
    out = []
    if country and mod:
        out.append(f"{lang}_{country}@{mod}")
    if country:
        out.append(f"{lang}_{country}")
    if mod:
        out.append(f"{lang}@{mod}")
    out.append(lang)
    return out


def reference_name(env: dict, names: dict, default: str) -> str:
    locale = next((env[v] for v in _LOCALE_VARS if env.get(v)), "")
    for k in reference_keys(locale):
        if k in names:
            return names[k]
    return default


def _scan_name(env: dict, names: dict, default: str) -> str | None:
    lines = ["[Desktop Entry]", "Type=Application", f"Name={default}", "Exec=x"]
    lines += [f"Name[{k}]={v}" for k, v in names.items()]
    clean = {k: v for k, v in os.environ.items() if k not in _LOCALE_VARS}
    clean.update(env)
    with patch.dict(os.environ, clean, clear=True):
        scanner = DesktopScanner(_ICONS)
    info = scanner._parse_content("\n".join(lines), "app.desktop")
    return info["name"] if info else None


_lang = st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=2, max_size=3)
_country = st.text(alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ", min_size=2, max_size=2)
_mod = st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=1, max_size=6)
_enc = st.sampled_from(["UTF-8", "utf8", "ISO-8859-1"])


@st.composite
def _locales(draw):
    lang = draw(_lang)
    country = draw(st.none() | _country)
    mod = draw(st.none() | _mod)
    enc = draw(st.none() | _enc)
    s = lang + (f"_{country}" if country else "")
    s += f".{enc}" if enc else ""
    s += f"@{mod}" if mod else ""
    return s


_locale_value = st.one_of(st.just(""), st.sampled_from(["C", "POSIX"]), _locales())
_value = st.text(alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghij0123456789", min_size=1, max_size=10)


@st.composite
def _case(draw):
    env = {v: draw(_locale_value) for v in _LOCALE_VARS if draw(st.booleans())}
    locale = next((env[v] for v in _LOCALE_VARS if env.get(v)), "")
    keys = list(reference_keys(locale))
    # Bias key candidates toward ones the locale could match
    pool = st.sampled_from(keys) if keys else _lang
    key_st = st.one_of(pool, _lang, _lang.flatmap(lambda lg: _country.map(lambda c: f"{lg}_{c}")))
    names = draw(st.dictionaries(key_st, _value, max_size=5))
    return env, names, draw(_value)


@settings(max_examples=200, deadline=None)
@given(case=_case())
def test_localized_name_matches_reference(case):
    env, names, default = case
    assert _scan_name(env, names, default) == reference_name(env, names, default)


def test_c_and_posix_use_unlocalized_name():
    names = {"C": "Wrong", "POSIX": "Wrong", "en": "Wrong"}
    assert _scan_name({"LANG": "C"}, names, "Default") == "Default"
    assert _scan_name({"LANG": "POSIX"}, names, "Default") == "Default"
    assert _scan_name({}, names, "Default") == "Default"


def test_encoding_suffix_is_stripped():
    assert DesktopScanner._locale_keys("de_DE.UTF-8") == ["de_DE", "de"]
    assert _scan_name({"LANG": "de_DE.UTF-8"}, {"de": "Hallo"}, "Hello") == "Hallo"


def test_modifier_and_order():
    assert DesktopScanner._locale_keys("sr_RS.UTF-8@latin") == [
        "sr_RS@latin",
        "sr_RS",
        "sr@latin",
        "sr",
    ]
    names = {"sr": "a", "sr@latin": "b", "sr_RS": "c", "sr_RS@latin": "d"}
    assert _scan_name({"LANG": "sr_RS@latin"}, names, "x") == "d"


def test_env_precedence_lc_all_over_lc_messages_over_lang():
    names = {"fr": "Bonjour", "de": "Hallo", "es": "Hola"}
    env = {"LC_ALL": "fr_FR.UTF-8", "LC_MESSAGES": "de_DE.UTF-8", "LANG": "es_ES.UTF-8"}
    assert _scan_name(env, names, "Hi") == "Bonjour"
    del env["LC_ALL"]
    assert _scan_name(env, names, "Hi") == "Hallo"
    del env["LC_MESSAGES"]
    assert _scan_name(env, names, "Hi") == "Hola"
