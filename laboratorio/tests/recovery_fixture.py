"""Deterministic recovery CLI peer for the isolated QML probe."""
import json
import os
from pathlib import Path
import sys
import time

assert os.environ["MAFU_NESTED"] and os.environ["ANANTA_UI_TEST"]
log = Path(__file__).with_name("recovery-requests")
calls = log.read_text().splitlines() if log.exists() else []
index = len(calls)
read = ["recuperar", "--json"]


def apply(step):
    return ["recuperar", "--json", "--aplicar", step]


expected = [read, apply("rollback"), read, read, read, apply("profile"), read, apply("repair"), read]
assert sys.argv[1:] == expected[index], (index, sys.argv)
with log.open("a") as output:
    print(json.dumps(sys.argv[1:]), file=output)


def step(available, reason):
    return {"available": available, "reason": reason}


def make_report(*, steps, safeMode, summary, ok=True, error="", installed=True,
                currentVersionOk=True, previous="", pending=False, pin="",
                pinMatch=True, compositorMode="systemd", configRepairable=False,
                hyprlandRepairable=False, profileUndoAvailable=False):
    return {
        "ok": ok,
        "state": {
            "pending": pending,
            "journalValid": True,
            "installed": installed,
            "previous": previous,
            "currentVersionOk": currentVersionOk,
            "pin": pin,
            "pinMatch": pinMatch,
            "compositorMode": compositorMode,
            "configRepairable": configRepairable,
            "hyprlandRepairable": hyprlandRepairable,
            "profileUndoAvailable": profileUndoAvailable,
            "profileUndoReason": "",
            "compositors": [],
            "portableRepairable": [],
        },
        "steps": steps,
        "safeMode": safeMode,
        "summary": summary,
        "error": error,
    }


no_pending = "Não há atualização interrompida para finalizar."
no_profile = "Não há um backup de perfil válido para restaurar."
healthy_steps = {
    "finish": step(False, no_pending),
    "rollback": step(False, "A versão atual está íntegra; não é necessário voltar."),
    "repair": step(False, "Não foi encontrada uma configuração segura para reparar."),
    "profile": step(False, no_profile),
}
rollback_steps = {
    "finish": step(False, no_pending),
    "rollback": step(True, "A versão atual não confere e há uma versão anterior íntegra."),
    "repair": step(False, "A versão instalada precisa ser restaurada antes de reparar a sessão."),
    "profile": step(False, no_profile),
}
profile_reason = "Há uma restauração de perfil disponível; ela exige uma chamada explícita."
profile_steps = {
    "finish": step(False, no_pending),
    "rollback": step(False, "A versão atual está íntegra; não é necessário voltar."),
    "repair": step(False, "Não foi encontrada uma configuração segura para reparar."),
    "profile": step(True, profile_reason),
}
repair_steps = {
    "finish": step(False, no_pending),
    "rollback": step(False, "A versão atual está íntegra; não é necessário voltar."),
    "repair": step(True, "A configuração da sessão pode ser reparada sem reiniciar a sessão."),
    "profile": step(False, no_profile),
}
rollback_report = make_report(
    steps=rollback_steps, safeMode="rollback", currentVersionOk=False,
    previous="b" * 64,
    summary="A versão atual não confere; há uma versão anterior íntegra para voltar.",
)
healthy_report = make_report(
    steps=healthy_steps, safeMode="healthy", previous="b" * 64,
    summary="A instalação está íntegra e não precisa de recuperação.",
)
profile_report = make_report(
    steps=profile_steps, safeMode="editor", profileUndoAvailable=True,
    summary="O perfil tem uma restauração disponível; os dados pessoais serão preservados.",
)
repair_report = make_report(
    steps=repair_steps, safeMode="repair", compositorMode="hyprland.conf",
    configRepairable=True, hyprlandRepairable=True,
    summary="A instalação pode ser recuperada sem reiniciar a sessão.",
)

if index == 3:
    print('{"ok":true}')
    sys.exit(0)
if index == 8:
    print(json.dumps({"ok": False, "reason": "managed"}))
    sys.exit(1)
if index == 0:
    result = rollback_report
elif index == 1:
    time.sleep(.25)
    result = {
        "ok": True,
        "report": rollback_report,
        "after": healthy_report,
        "applied": [{"action": "rollback", "result": "rolled back"}],
        "skipped": [
            {"action": "finish", "reason": no_pending},
            {"action": "repair", "reason": rollback_steps["repair"]["reason"]},
            {"action": "profile", "reason": no_profile},
        ],
        "errors": [],
    }
elif index == 2:
    result = healthy_report
elif index == 4:
    result = profile_report
elif index == 5:
    time.sleep(.25)
    result = {
        "ok": True,
        "report": profile_report,
        "after": healthy_report,
        "applied": [{"action": "profile", "result": {
            "ok": True,
            "warnings": [f"Aviso {i}: " + "detalhe " * 20 for i in range(48)],
        }}],
        "skipped": [
            {"action": "finish", "reason": no_pending},
            {"action": "rollback", "reason": profile_steps["rollback"]["reason"]},
            {"action": "repair", "reason": profile_steps["repair"]["reason"]},
        ],
        "errors": [],
    }
elif index == 6:
    result = repair_report
elif index == 7:
    time.sleep(.25)
    result = {
        "ok": True,
        "report": repair_report,
        "after": healthy_report,
        "applied": [{"action": "repair", "result": "configured"}],
        "skipped": [
            {"action": "finish", "reason": no_pending},
            {"action": "rollback", "reason": repair_steps["rollback"]["reason"]},
            {"action": "profile", "reason": no_profile},
        ],
        "errors": [],
    }
else:
    raise AssertionError(index)
print(json.dumps(result))
