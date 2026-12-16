#!/usr/bin/env python3
"""Backend local de preferências do protótipo Jay (laboratório).

Uso:
    python3 jay_config.py '<json>'

O pedido é um objeto JSON com ``op`` igual a ``read``, ``save`` ou ``undo``
e sempre um ``connector`` (por exemplo ``VO-Lab``).  ``save`` e ``undo``
também recebem ``revision``; ``save`` recebe ``values`` com todos os campos
visíveis do esquema, usando o id do campo como chave.

A resposta é sempre exatamente uma linha JSON em stdout.  Em caso de sucesso
ela contém ``ok``, ``error``, ``revision``, ``values``, ``connector``,
``backup`` e ``exists``.  Em caso de erro contém apenas ``ok`` e ``error``,
ambos em português.

O arquivo principal é

    $XDG_STATE_HOME/jay-preview/config.toml

(ou ``~/.local/state/jay-preview/config.toml`` quando a variável não existe).
Ele é a cópia de trabalho do laboratório; ``~/.config/jay`` nunca é alterado.
``config.toml.bak`` guarda a versão imediatamente anterior para o ``undo``.
``profile.lock`` serializa as gravações da GUI e dos perfis neste diretório.

O esquema é lido de ``jay.json`` ao lado deste arquivo.  Para testes ou para
usar outro esquema, defina ``JAY_CONFIG_SCHEMA`` com o caminho do arquivo.
``laboratorio/vendor`` é colocado no ``sys.path`` quando existe, para que o
``tomlkit`` possa ser fornecido junto com o laboratório.
"""

from __future__ import annotations

from contextlib import contextmanager
import copy
import fcntl
import hashlib
import json
import math
import os
import re
import stat
import sys
import tempfile
import threading
import traceback
from pathlib import Path

# ---------------------------------------------------------------------------
# Dependência e caminhos
# ---------------------------------------------------------------------------

_HERE = Path(__file__).resolve().parent
for _extra in (_HERE / "vendor", _HERE):
    if _extra.is_dir() and str(_extra) not in sys.path:
        sys.path.insert(0, str(_extra))

try:  # pragma: no cover - depende do ambiente
    import tomlkit
except Exception:  # pragma: no cover
    tomlkit = None

APP_DIR = "jay-preview"
CONFIG_NAME = "config.toml"
BACKUP_SUFFIX = ".bak"
NEW_REVISION = "new"

KINDS = {"bool", "range", "choice", "key", "color"}
MODIFIERS = {
    "shift",
    "lock",
    "ctrl",
    "mod1",
    "mod2",
    "mod3",
    "mod4",
    "mod5",
    "caps",
    "alt",
    "num",
    "logo",
    "release",
}
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
KEYSYM_RE = re.compile(r"^[A-Za-z0-9_]+$")

_MISSING = object()


class JayError(Exception):
    """Erro esperado, mostrado ao usuário em português."""


class ProfileLockBusy(JayError):
    """Another writer owns this private profile for a short transaction."""


def _state_home() -> Path:
    raw = os.environ.get("XDG_STATE_HOME")
    if raw:
        return Path(raw).expanduser()
    return Path.home() / ".local" / "state"


def config_path() -> Path:
    if (os.environ.get("ANANTA_DAILY") == "1" and os.environ.get("ANANTA_SESSION_BACKEND") == "hyprland"
            and os.environ.get("ANANTA_SESSION_ROLE") == "attached" and "MAFU_NESTED" not in os.environ):
        return _state_home() / "ananta/daily" / CONFIG_NAME
    return _state_home() / APP_DIR / CONFIG_NAME


_writer = threading.local()


@contextmanager
def profile_lock():
    """Serialize revision checks and writes, including nested profile transactions."""
    directory = config_path().parent
    owner = (os.getpid(), directory)
    if getattr(_writer, "owner", None) == owner:
        yield
        return
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    previous = getattr(_writer, "owner", None)
    try:
        fd = os.open(directory / "profile.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    except OSError as exc:
        raise JayError("não consegui bloquear as operações de perfis") from exc
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ProfileLockBusy("outra operação de perfis está em andamento; tente novamente") from exc
        except OSError as exc:
            raise JayError("não consegui bloquear as operações de perfis") from exc
        _writer.owner = owner
        yield
    finally:
        _writer.owner = previous
        os.close(fd)


def backup_path() -> Path:
    return config_path().with_name(CONFIG_NAME + BACKUP_SUFFIX)


def schema_path() -> Path:
    raw = os.environ.get("JAY_CONFIG_SCHEMA") or os.environ.get("JAY_SCHEMA")
    if raw:
        return Path(raw).expanduser()
    return _HERE / "jay.json"


def _revision_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def _read_bytes(path: Path):
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError:
        raise JayError("não consegui ler as preferências atuais")


def _atomic_write(path: Path, data: bytes, mode: int = 0o600) -> None:
    """Grava ``data`` de forma atômica (temporário no mesmo diretório + replace)."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, raw_tmp = tempfile.mkstemp(
            dir=str(path.parent), prefix="." + path.name + ".", suffix=".tmp"
        )
    except OSError:
        raise JayError("não consegui gravar as preferências")

    tmp = Path(raw_tmp)
    try:
        try:
            os.fchmod(fd, mode)
        except OSError:
            pass
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise JayError("não consegui gravar as preferências")


def _existing_mode(path: Path) -> int:
    try:
        return stat.S_IMODE(path.stat().st_mode)
    except OSError:
        return 0o600


# ---------------------------------------------------------------------------
# Esquema
# ---------------------------------------------------------------------------


def _validate_path(path: str, field_id: str) -> None:
    if not isinstance(path, str) or not path:
        raise JayError(f"o esquema de preferências não tem caminho para '{field_id}'")
    parts = path.split(".")
    for part in parts:
        if not part or part != part.strip() or "/" in part:
            raise JayError("o esquema de preferências tem um caminho inválido")


def load_schema(path=None) -> list:
    """Carrega e valida o esqueleto de preferências; devolve a lista de campos."""
    source = Path(path) if path is not None else schema_path()
    try:
        text = source.read_text(encoding="utf-8")
    except OSError:
        raise JayError("esquema de preferências não encontrado")
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise JayError("esquema de preferências inválido")

    if not isinstance(data, dict) or not isinstance(data.get("groups"), list):
        raise JayError("esquema de preferências inválido")

    fields = []
    seen_ids = set()
    seen_actions = set()

    for group in data["groups"]:
        if not isinstance(group, dict):
            raise JayError("esquema de preferências inválido")
        group_id = group.get("id")
        if not isinstance(group_id, str) or not group_id:
            raise JayError("esquema de preferências inválido")
        raw_fields = group.get("fields")
        if not isinstance(raw_fields, list):
            raise JayError("esquema de preferências inválido")

        for raw in raw_fields:
            if not isinstance(raw, dict):
                raise JayError("esquema de preferências inválido")

            field_id = raw.get("id")
            if not isinstance(field_id, str) or not field_id:
                raise JayError("esquema de preferências inválido")
            if field_id in seen_ids:
                raise JayError("esquema de preferências tem campos repetidos")
            seen_ids.add(field_id)

            kind = raw.get("kind")
            if kind not in KINDS:
                raise JayError("esquema de preferências usa um tipo desconhecido")
            if not isinstance(raw.get("label"), str):
                raise JayError("esquema de preferências inválido")
            if "default" not in raw:
                raise JayError("esquema de preferências inválido")

            field = copy.deepcopy(raw)
            field["_group"] = group_id

            if kind == "key":
                action = field.get("action")
                if not isinstance(action, str) or not action.strip():
                    raise JayError("esquema de preferências tem atalho sem ação")
                action = action.strip()
                if action in seen_actions:
                    raise JayError("esquema de preferências tem atalhos repetidos")
                seen_actions.add(action)
                field["action"] = action
                field.pop("path", None)
            else:
                path_value = field.get("path")
                _validate_path(path_value, field_id)
                field["path"] = path_value

            if kind == "choice":
                choices = field.get("choices")
                if not isinstance(choices, list) or not choices:
                    raise JayError("esquema de preferências tem escolha sem opções")
                for choice in choices:
                    if not isinstance(choice, dict) or "value" not in choice:
                        raise JayError("esquema de preferências inválido")

            fields.append(field)

    return fields


# ---------------------------------------------------------------------------
# Leitura de valores
# ---------------------------------------------------------------------------


def _is_table(value) -> bool:
    if isinstance(value, (str, bytes, list, tuple)):
        return False
    return hasattr(value, "get") and hasattr(value, "__setitem__") and hasattr(value, "items")


def _scalar(value):
    unwrap = getattr(value, "unwrap", None)
    if callable(unwrap):
        try:
            return unwrap()
        except Exception:
            pass
    return value


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _same_value(left, right) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return isinstance(left, bool) and isinstance(right, bool) and left == right
    if _is_number(left) and _is_number(right):
        return left == right
    if isinstance(left, str) and isinstance(right, str):
        return left == right
    return False


def _fmt_number(value) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).replace(".", ",")


def _lookup(plain, path: str):
    node = plain
    for part in path.split("."):
        if not isinstance(node, dict):
            return _MISSING
        node = node.get(part, _MISSING)
        if node is _MISSING:
            return _MISSING
    return node


def _find_output(plain, connector: str):
    outputs = plain.get("outputs")
    if not isinstance(outputs, list):
        return None
    for entry in reversed(outputs):
        if not isinstance(entry, dict):
            continue
        match = entry.get("match")
        if isinstance(match, dict) and match.get("connector") == connector:
            return entry
    return None


def _find_input(plain):
    inputs = plain.get("inputs")
    if not isinstance(inputs, list):
        return None
    for entry in reversed(inputs):
        if not isinstance(entry, dict):
            continue
        match = entry.get("match")
        if not isinstance(match, dict) or len(match) != 1:
            continue
        if match.get("is-pointer") is True:
            return entry
    return None


_PLACEMENT_NAME = "ananta-window-placement"
_GROUP_OPTION = "grp:win_space_toggle"


def _owned_placement(item):
    # Never claim an application-specific rule or delete an external action.
    return (isinstance(item, dict) and item.get("name") == _PLACEMENT_NAME
            and not item.get("match") and set(item) <= {"name", "match", "initial-tile-state"})


def _layout_options(names):
    return [v.strip() for v in str(names.get("options", "")).split(",") if v.strip()]


def _option_family(value, kind):
    if kind == "caps":
        return value.startswith("caps:") or value == "ctrl:nocaps"
    return kind == "compose" and value.startswith("compose:")


def _preference(plain, field):
    kind = field["path"].split(".", 1)[1]
    if kind == "placement":
        return next((rule.get("initial-tile-state", "auto") for rule in plain.get("windows", [])
                     if _owned_placement(rule)), "auto")
    names = _lookup(plain, "keymap.rmlvo")
    if not isinstance(names, dict):
        return _MISSING
    if kind == "keyboard":
        for option in field["choices"]:
            if (option.get("layout") == names.get("layout", "")
                    and option.get("variants", "") == names.get("variants", "")
                    and option.get("model", "pc105") == names.get("model", "pc105")
                    and (option["value"] != "br-us" or _GROUP_OPTION in _layout_options(names))):
                return option["value"]
        return _MISSING
    return next((opt for opt in _layout_options(names) if _option_family(opt, kind)), "")


def _set_placement(doc, value):
    windows = doc.get("windows")
    if windows is None and value == "auto":
        return
    if windows is None:
        doc["windows"] = tomlkit.aot()
        windows = doc["windows"]
    if not isinstance(windows, (tomlkit.items.AoT, tomlkit.items.Array)):
        raise JayError("O formato das regras de janelas não é compatível.")
    for index, rule in enumerate(windows):
        if not isinstance(rule, dict) or rule.get("name") != _PLACEMENT_NAME:
            continue
        if not _owned_placement(rule):
            raise JayError("Uma regra de janela personalizada já usa esse nome.")
        if value == "auto":
            del windows[index]
            if not windows:
                del doc["windows"]
        else:
            rule["initial-tile-state"] = value
        return
    if value != "auto":
        rule = tomlkit.table() if isinstance(windows, tomlkit.items.AoT) else tomlkit.inline_table()
        rule["name"] = _PLACEMENT_NAME
        rule["initial-tile-state"] = value
        windows.append(rule)


def _set_preference(doc, field, value):
    kind = field["path"].split(".", 1)[1]
    if kind == "placement":
        _set_placement(doc, value)
        return
    if "keymap" not in doc:
        doc["keymap"] = tomlkit.inline_table()
    mapping = doc["keymap"]
    if not isinstance(mapping, dict) or any(k in mapping for k in ("name", "path", "map")):
        raise JayError("Este teclado usa um mapa personalizado do Jay. Ele foi preservado.")
    if "rmlvo" not in mapping:
        mapping["rmlvo"] = tomlkit.inline_table()
    names = mapping["rmlvo"]
    if not isinstance(names, dict):
        raise JayError("Não foi possível ler o layout atual.")
    previous = options = _layout_options(names)
    if kind == "keyboard":
        selected = next(item for item in field["choices"] if value == item["value"])
        if names.get("layout") == "br,us" and _GROUP_OPTION in options:
            options = [item for item in options if item != _GROUP_OPTION]
        for key in ("model", "layout", "variants"):
            if key in selected:
                names[key] = selected[key]
            elif key in names:
                del names[key]
        if value == "br-us":
            options = [item for item in options if not item.startswith("grp:")] + [_GROUP_OPTION]
    elif kind in ("caps", "compose"):
        options = [item for item in options if not _option_family(item, kind)]
        if value:
            options.append(value)
    else:
        raise JayError("Preferência desconhecida.")
    if previous != options:
        if options:
            names["options"] = ",".join(options)
        elif "options" in names:
            del names["options"]


def _value_from_plain(plain, field, connector: str):
    path = field["path"]
    if path.startswith("ananta."):
        return _preference(plain, field)
    if path.startswith("monitor."):
        entry = _find_output(plain, connector)
        if entry is None:
            return _MISSING
        return _lookup(entry, path[len("monitor.") :])
    if path.startswith("pointer."):
        entry = _find_input(plain)
        if entry is None:
            return _MISSING
        return _lookup(entry, path[len("pointer.") :])
    return _lookup(plain, path)


def _normalize_key(value: str) -> str:
    """Valida e normaliza uma combinação de teclas; vazio significa desativado."""
    if not isinstance(value, str):
        raise JayError("atalho inválido")
    raw = value.strip()
    if raw == "":
        return ""

    parts = raw.split("-")
    keysym = parts[-1]
    if not keysym or not KEYSYM_RE.match(keysym):
        raise JayError("atalho inválido")

    modifiers = []
    for modifier in parts[:-1]:
        lowered = modifier.lower()
        if lowered not in MODIFIERS:
            raise JayError("atalho inválido")
        if lowered in modifiers:
            raise JayError("atalho inválido")
        modifiers.append(lowered)

    return "-".join(modifiers + [keysym])


def _try_normalize_key(value) -> str:
    try:
        return _normalize_key(value)
    except JayError:
        return ""


def _find_action_key(plain, action: str):
    shortcuts = plain.get("shortcuts")
    if not isinstance(shortcuts, dict):
        return None
    for key, value in shortcuts.items():
        if isinstance(value, str) and value == action:
            normalized = _try_normalize_key(key)
            if normalized:
                return normalized
    return None


def _canonical_number(field, value):
    parts = [field.get("default"), field.get("min"), field.get("max"), field.get("step")]
    numeric_parts = [part for part in parts if _is_number(part)]
    integer_domain = bool(numeric_parts) and all(isinstance(part, int) for part in numeric_parts)

    if integer_domain:
        if isinstance(value, float):
            if not value.is_integer():
                raise JayError(
                    "valor inválido para '{}': precisa ser um número inteiro".format(
                        field.get("label") or field["id"]
                    )
                )
            return int(value)
        return int(value)
    return float(value)


def _check_range(field, value):
    label = field.get("label") or field["id"]
    if isinstance(value, float) and not math.isfinite(value):
        raise JayError("valor inválido para '{}': precisa ser um número".format(label))
    number = _canonical_number(field, value)

    minimum = field.get("min")
    maximum = field.get("max")
    step = field.get("step")

    if _is_number(minimum) and number < minimum:
        raise JayError(
            "valor inválido para '{}': o mínimo é {}".format(label, _fmt_number(minimum))
        )
    if _is_number(maximum) and number > maximum:
        raise JayError(
            "valor inválido para '{}': o máximo é {}".format(label, _fmt_number(maximum))
        )
    if _is_number(step) and step > 0:
        base = minimum if _is_number(minimum) else 0
        position = (float(number) - float(base)) / float(step)
        if abs(position - round(position)) > 1e-6:
            raise JayError(
                "valor inválido para '{}': use passos de {}".format(
                    label, _fmt_number(step)
                )
            )
    return number


def _choice_matches(field, value):
    for choice in field.get("choices") or []:
        if isinstance(choice, dict) and _same_value(value, choice.get("value")):
            return copy.deepcopy(choice.get("value"))
    return _MISSING


def _validate_value(field, value):
    """Valida um valor vindo da interface e devolve sua forma canônica."""
    kind = field["kind"]
    label = field.get("label") or field["id"]

    if kind == "bool":
        if not isinstance(value, bool):
            raise JayError("valor inválido para '{}': precisa ser verdadeiro ou falso".format(label))
        return value

    if kind == "range":
        if not _is_number(value):
            raise JayError("valor inválido para '{}': precisa ser um número".format(label))
        return _check_range(field, value)

    if kind == "choice":
        canonical = _choice_matches(field, value)
        if canonical is _MISSING:
            raise JayError("valor inválido para '{}': escolha inválida".format(label))
        return canonical

    if kind == "color":
        if not isinstance(value, str) or not COLOR_RE.match(value):
            raise JayError("valor inválido para '{}': use uma cor #rrggbb".format(label))
        return value

    if kind == "key":
        try:
            return _normalize_key(value)
        except JayError:
            raise JayError("atalho inválido para '{}'".format(label))

    raise JayError("o esquema de preferências usa um tipo desconhecido")


def _coerce_read(field, raw):
    """Converte um valor do arquivo para o tipo da interface; inválido vira default."""
    kind = field["kind"]
    default = copy.deepcopy(field.get("default"))

    if kind == "bool":
        return raw if isinstance(raw, bool) else default

    if kind == "range":
        if not _is_number(raw):
            return default
        try:
            return _check_range(field, raw)
        except JayError:
            return default

    if kind == "choice":
        canonical = _choice_matches(field, raw)
        return default if canonical is _MISSING else canonical

    if kind == "color":
        if isinstance(raw, str) and COLOR_RE.match(raw):
            return raw
        return default

    return default


def _effective_values(plain, fields, connector: str, exists: bool) -> dict:
    values = {}
    for field in fields:
        fid = field["id"]
        if field["kind"] == "key":
            if not exists:
                values[fid] = copy.deepcopy(field.get("default", ""))
            else:
                found = _find_action_key(plain, field["action"])
                values[fid] = found if found is not None else ""
            continue

        raw = _value_from_plain(plain, field, connector)
        if raw is _MISSING:
            values[fid] = copy.deepcopy(field.get("default"))
        else:
            values[fid] = _coerce_read(field, raw)
    return values


# ---------------------------------------------------------------------------
# Escrita de valores
# ---------------------------------------------------------------------------


def _toml_table():
    return tomlkit.table()


def _toml_inline_table():
    return tomlkit.inline_table()


def _ensure_container(parent, key):
    """Garante que ``parent[key]`` é uma tabela e devolve a tabela."""
    current = parent.get(key, _MISSING) if hasattr(parent, "get") else _MISSING
    if _is_table(current):
        return current

    fresh = _toml_inline_table() if isinstance(parent, _inline_table_types()) else _toml_table()
    parent[key] = fresh
    return fresh


def _inline_table_types():
    if tomlkit is None:
        return ()
    return (tomlkit.items.InlineTable,)


def _set_path(node, parts, value):
    current = node
    for part in parts[:-1]:
        current = _ensure_container(current, part)
    current[parts[-1]] = value


def _new_output(doc, connector: str):
    if tomlkit is None:  # pragma: no cover - main barra antes
        raise JayError("a dependência tomlkit não está disponível")
    outputs = doc.get("outputs", _MISSING)
    if outputs is _MISSING:
        outputs = tomlkit.aot()
        doc["outputs"] = outputs
    elif isinstance(outputs, tomlkit.items.Array) and len(outputs) == 0:
        outputs = tomlkit.aot()
        doc["outputs"] = outputs
    elif not isinstance(outputs, tomlkit.items.AoT):
        raise JayError("as preferências atuais não puderam ser interpretadas")

    entry = _toml_table()
    match = _toml_table()
    match["connector"] = connector
    entry["match"] = match
    outputs.append(entry)
    return entry


def _select_output(doc, connector: str):
    outputs = doc.get("outputs", _MISSING)
    if isinstance(outputs, tomlkit.items.AoT):
        for entry in reversed(list(outputs)):
            match = entry.get("match") if _is_table(entry) else None
            if _is_table(match) and _scalar(match.get("connector")) == connector:
                return entry
    return _new_output(doc, connector)


def _new_input(doc):
    inputs = doc.get("inputs", _MISSING)
    if inputs is _MISSING:
        inputs = tomlkit.aot()
        doc["inputs"] = inputs
    elif isinstance(inputs, tomlkit.items.Array) and len(inputs) == 0:
        inputs = tomlkit.aot()
        doc["inputs"] = inputs
    elif not isinstance(inputs, tomlkit.items.AoT):
        raise JayError("as preferências atuais não puderam ser interpretadas")

    entry = _toml_table()
    match = _toml_table()
    match["is-pointer"] = True
    entry["match"] = match
    inputs.append(entry)
    return entry


def _select_input(doc):
    inputs = doc.get("inputs", _MISSING)
    if isinstance(inputs, tomlkit.items.AoT):
        for entry in reversed(list(inputs)):
            match = entry.get("match") if _is_table(entry) else None
            if not _is_table(match) or len(match) != 1:
                continue
            if _scalar(match.get("is-pointer")) is True:
                return entry
    return _new_input(doc)


def _write_field(doc, field, value, connector: str) -> None:
    path = field["path"]
    if path.startswith("ananta."):
        _set_preference(doc, field, value)
        return
    if path.startswith("monitor."):
        target = _select_output(doc, connector)
        parts = path[len("monitor.") :].split(".")
    elif path.startswith("pointer."):
        target = _select_input(doc)
        parts = path[len("pointer.") :].split(".")
    else:
        target = doc
        parts = path.split(".")
    _set_path(target, parts, value)


def _shortcut_value(value):
    return value if isinstance(value, str) else None


def _check_shortcut_conflicts(plain, key_fields, desired, key_write_ids):
    """Valida trocas/desativações antes de tocar no documento."""
    shortcuts = plain.get("shortcuts")
    if not isinstance(shortcuts, dict):
        shortcuts = {}

    removed_actions = set()
    for field in key_fields:
        if field["id"] in key_write_ids:
            removed_actions.add(field["action"])

    from bindings import canonical
    planned = {canonical(k): v for k, v in plain.get("complex-shortcuts", {}).items()}
    for key, value in shortcuts.items():
        action = _shortcut_value(value)
        if action is not None and action in removed_actions:
            continue
        planned[canonical(key)] = value

    claims = {}
    for field in key_fields:
        if field["id"] not in key_write_ids:
            continue
        action = field["action"]
        wanted = desired[field["id"]]
        if wanted == "":
            continue

        occupying = planned.get(canonical(wanted), _MISSING)
        if occupying is not _MISSING:
            occupying_action = _shortcut_value(occupying)
            if occupying_action != action:
                raise JayError(
                    "conflito de atalho: '{}' já está em uso".format(wanted)
                )
        claimed = claims.get(canonical(wanted))
        if claimed is not None and claimed != action:
            raise JayError("conflito de atalho: '{}' já está em uso".format(wanted))
        claims[canonical(wanted)] = action
        planned[canonical(wanted)] = action


def _apply_shortcuts(doc, key_fields, desired, key_write_ids):
    shortcuts = doc.get("shortcuts", _MISSING)
    if shortcuts is _MISSING:
        shortcuts = _toml_table()
        doc["shortcuts"] = shortcuts
    elif not _is_table(shortcuts):
        raise JayError("as preferências atuais não puderam ser interpretadas")

    removed_actions = set()
    for field in key_fields:
        if field["id"] in key_write_ids:
            removed_actions.add(field["action"])

    for key in list(shortcuts.keys()):
        value = _shortcut_value(shortcuts.get(key))
        if value is not None and value in removed_actions:
            del shortcuts[key]

    for field in key_fields:
        if field["id"] not in key_write_ids:
            continue
        wanted = desired[field["id"]]
        if wanted:
            shortcuts[wanted] = field["action"]


def _parse(data: bytes):
    if tomlkit is None:
        raise JayError("a dependência tomlkit não está disponível")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise JayError("as preferências atuais não puderam ser lidas")
    try:
        return tomlkit.parse(text)
    except Exception:
        raise JayError("as preferências atuais não puderam ser lidas")


def _dump(doc) -> bytes:
    try:
        text = tomlkit.dumps(doc)
        tomlkit.parse(text)  # nunca gravar um arquivo que não possa ser relido
    except Exception:
        raise JayError("não consegui preparar as preferências para gravação")
    if not text.endswith("\n"):
        text += "\n"
    return text.encode("utf-8")


def _repeat_rate_ids(fields):
    ids = set()
    for field in fields:
        if field["kind"] == "key":
            continue
        path = field.get("path") or ""
        if field.get("_group") == "repeat-rate" or path.startswith("repeat-rate."):
            ids.add(field["id"])
    return ids


# ---------------------------------------------------------------------------
# Operações
# ---------------------------------------------------------------------------


def _ok(connector, revision, values, backup, exists):
    return {
        "ok": True,
        "error": "",
        "revision": revision,
        "values": values,
        "connector": connector,
        "backup": bool(backup),
        "exists": bool(exists),
    }


def read_state(connector: str, fields=None):
    if fields is None:
        fields = load_schema()

    path = config_path()
    data = _read_bytes(path)
    if data is None:
        values = {field["id"]: copy.deepcopy(field.get("default")) for field in fields}
        return _ok(connector, NEW_REVISION, values, False, False)

    doc = _parse(data)
    plain = doc.unwrap()
    values = _effective_values(plain, fields, connector, True)
    return _ok(connector, _revision_of(data), values, backup_path().is_file(), True)


def _revision_conflict() -> JayError:
    return JayError("revisão desatualizada; recarregue as preferências antes de salvar")


@profile_lock()
def save_state(connector: str, revision: str, values: dict, fields=None):
    if fields is None:
        fields = load_schema()

    path = config_path()
    old = _read_bytes(path)
    actual = NEW_REVISION if old is None else _revision_of(old)
    if revision != actual:
        raise _revision_conflict()

    exists = old is not None
    if exists:
        doc = _parse(old)
        plain = doc.unwrap()
    else:
        if tomlkit is None:
            raise JayError("a dependência tomlkit não está disponível")
        doc = tomlkit.document()
        plain = {}

    current = _effective_values(plain, fields, connector, exists)

    desired = {}
    for field in fields:
        fid = field["id"]
        if fid in values:
            desired[fid] = _validate_value(field, values[fid])
        else:
            desired[fid] = copy.deepcopy(current[fid])

    changed = {field["id"] for field in fields if desired[field["id"]] != current[field["id"]]}

    repeat_ids = _repeat_rate_ids(fields)
    if repeat_ids and changed & repeat_ids:
        changed |= repeat_ids

    write_ids = set(changed) if exists else {field["id"] for field in fields}

    key_fields = [field for field in fields if field["kind"] == "key"]
    key_write_ids = {
        field["id"]
        for field in key_fields
        if field["id"] in write_ids and (exists or desired[field["id"]] != "")
    }

    # Toda validação de conflito/troca acontece antes de alterar o documento.
    if key_write_ids:
        _check_shortcut_conflicts(plain, key_fields, desired, key_write_ids)

    if exists and not write_ids:
        return _ok(
            connector,
            actual,
            copy.deepcopy(current),
            backup_path().is_file(),
            True,
        )

    for field in fields:
        if field["kind"] == "key" or field["id"] not in write_ids:
            continue
        if not connector and field.get("path", "").startswith("monitor."):
            continue
        _write_field(doc, field, desired[field["id"]], connector)

    if key_write_ids:
        _apply_shortcuts(doc, key_fields, desired, key_write_ids)
    if key_write_ids or "window_management_key" in write_ids:
        from bindings import configure
        try:
            configure(doc, desired, initial=not exists)
        except ValueError as exc:
            raise JayError("conflito ao associar os atalhos da shell") from exc

    new_bytes = _dump(doc)
    mode = _existing_mode(path) if exists else 0o600

    if old is not None:
        backup = backup_path()
        backup_mode = _existing_mode(backup) if backup.exists() else mode
        _atomic_write(backup, old, mode=backup_mode)
    else:
        try:
            backup_path().unlink()
        except OSError:
            pass

    _atomic_write(path, new_bytes, mode=mode)

    fresh = doc.unwrap()
    result_values = _effective_values(fresh, fields, connector, True)
    return _ok(connector, _revision_of(new_bytes), result_values, backup_path().is_file(), True)


@profile_lock()
def undo_state(connector: str, revision: str, fields=None):
    if fields is None:
        fields = load_schema()

    path = config_path()
    current_bytes = _read_bytes(path)
    actual = NEW_REVISION if current_bytes is None else _revision_of(current_bytes)
    if revision != actual:
        raise JayError("revisão desatualizada; recarregue as preferências antes de desfazer")

    backup = backup_path()
    if not backup.is_file():
        raise JayError("não há alteração para desfazer")

    try:
        previous = backup.read_bytes()
    except OSError:
        raise JayError("não consegui ler o backup das preferências")

    doc = _parse(previous)  # garante que o backup é um TOML válido

    mode = _existing_mode(path) if path.exists() else 0o600
    _atomic_write(path, previous, mode=mode)
    try:
        backup.unlink()
    except OSError:
        pass

    values = _effective_values(doc.unwrap(), fields, connector, True)
    return _ok(connector, _revision_of(previous), values, False, True)


# ---------------------------------------------------------------------------
# Entrada/saída
# ---------------------------------------------------------------------------


def handle_request(request):
    if not isinstance(request, dict):
        raise JayError("pedido inválido")

    operation = request.get("op")
    if not isinstance(operation, str) or operation not in {"read", "save", "undo"}:
        raise JayError("operação desconhecida")

    connector = request.get("connector")
    if not isinstance(connector, str) or not connector.strip():
        raise JayError("conector ausente")
    connector = connector.strip()

    fields = load_schema()

    if operation == "read":
        return read_state(connector, fields)

    revision = request.get("revision")
    if not isinstance(revision, str) or not revision:
        raise JayError("revisão ausente")

    if operation == "save":
        values = request.get("values")
        if not isinstance(values, dict):
            raise JayError("valores ausentes")
        return save_state(connector, revision, values, fields)

    return undo_state(connector, revision, fields)


def _respond(payload) -> None:
    try:
        line = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError):
        line = json.dumps(
            {"ok": False, "error": "erro interno ao processar as preferências"},
            ensure_ascii=False,
            separators=(",", ":"),
        )
    data = (line + "\n").encode("utf-8")
    buffer = getattr(sys.stdout, "buffer", None)
    if buffer is not None:
        buffer.write(data)
        buffer.flush()
    else:  # pragma: no cover - stdout sempre tem buffer nos processos reais
        sys.stdout.write(data.decode("utf-8"))
        sys.stdout.flush()


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        if len(args) != 1 or not args[0].strip():
            raise JayError("pedido ausente")
        try:
            request = json.loads(args[0])
        except json.JSONDecodeError:
            raise JayError("pedido inválido")
        payload = handle_request(request)
    except JayError as error:
        payload = {"ok": False, "error": str(error)}
    except Exception:
        if os.environ.get("JAY_CONFIG_DEBUG") == "1":
            traceback.print_exc()
        payload = {"ok": False, "error": "erro interno ao processar as preferências"}

    _respond(payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
