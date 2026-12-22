"""Pure recovery-plan decisions for a user installation snapshot."""


def plan(state: dict) -> dict:
    """Return deterministic, side-effect-free recovery choices for ``state``."""
    if not isinstance(state, dict):
        raise TypeError("state precisa ser um dicionário.")

    pending = state.get("pending") is True
    journal_valid = state.get("journalValid", True) is True
    installed = state.get("installed") is True
    current_ok = state.get("currentVersionOk") is True
    previous = isinstance(state.get("previous"), str) and bool(state["previous"])
    pin = state.get("pin")
    pin_mismatch = isinstance(pin, str) and bool(pin) and state.get("pinMatch") is False
    mode = state.get("compositorMode")
    mode = mode.lower() if isinstance(mode, str) else ""
    profile_available = state.get("profileUndoAvailable") is True
    portable_repair = bool(state.get("portableRepairable"))

    finish_available = pending and journal_valid
    rollback_available = not pending and installed and not current_ok and previous
    repair_available = (
        not pending
        and installed
        and current_ok
        and (
            portable_repair
            or (mode != "end4" and (state.get("configRepairable") is True or pin_mismatch))
        )
    )

    steps = {
        "finish": {
            "available": finish_available,
            "reason": (
                "Há uma atualização interrompida que pode ser finalizada com segurança."
                if finish_available else
                "O registro da atualização interrompida está inválido; os arquivos foram preservados."
                if pending else
                "Não há atualização interrompida para finalizar."
            ),
        },
        "rollback": {
            "available": rollback_available,
            "reason": (
                "A versão atual não confere e há uma versão anterior íntegra."
                if rollback_available else
                "Finalize primeiro a atualização interrompida."
                if pending else
                "Instale a Ananta antes de voltar a uma versão anterior."
                if not installed else
                "A versão atual está íntegra; não é necessário voltar."
                if current_ok else
                "Não há uma versão anterior disponível para restauração."
            ),
        },
        "repair": {
            "available": repair_available,
            "reason": (
                "A configuração da sessão pode ser reparada sem reiniciar a sessão."
                if repair_available else
                "Finalize primeiro a atualização interrompida."
                if pending else
                "Instale a Ananta antes de reparar a configuração da sessão."
                if not installed else
                "A versão instalada precisa ser restaurada antes de reparar a sessão."
                if not current_ok else
                "A configuração end4-pC é preservada e não será alterada."
                if mode == "end4" else
                "Não foi encontrada uma configuração segura para reparar."
            ),
        },
        "profile": {
            "available": profile_available,
            "reason": (
                "Há uma restauração de perfil disponível; ela exige uma chamada explícita."
                if profile_available else
                "Não há um backup de perfil válido para restaurar."
            ),
        },
    }

    if pending:
        safe_mode = (
            "repair" if journal_valid else "editor" if profile_available else "reinstall"
        )
    elif not installed:
        safe_mode = "editor" if profile_available else "reinstall"
    elif not current_ok:
        safe_mode = "rollback" if previous else "reinstall"
    elif repair_available:
        safe_mode = "repair"
    elif profile_available:
        safe_mode = "editor"
    else:
        safe_mode = "healthy"

    summaries = {
        "editor": "O perfil tem uma restauração disponível; os dados pessoais serão preservados.",
        "repair": "A instalação pode ser recuperada sem reiniciar a sessão.",
        "rollback": "A versão atual não confere; há uma versão anterior íntegra para voltar.",
        "reinstall": "Não há uma instalação íntegra para recuperar; reinstale para continuar.",
        "healthy": "A instalação está íntegra e não precisa de recuperação.",
    }
    if pending:
        summary = (
            "Finalize a atualização interrompida antes de qualquer outro reparo."
            if journal_valid else
            "O registro de atualização está inválido; nenhuma ação automática está disponível."
        )
    else:
        summary = summaries[safe_mode]

    return {"steps": steps, "safeMode": safe_mode, "summary": summary}
