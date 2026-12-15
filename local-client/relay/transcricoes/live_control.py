"""Gravação ao vivo acionável por HTTP (para o shell Electron/globalShortcut).

Usa `RecordingSession` (threads puras + numpy, sem Qt) de forma que o mesmo
código roda no desktop PySide e no sidecar headless. Uma única sessão por
processo: start com sessão ativa retorna erro (409 na API).
"""
from __future__ import annotations

import logging
import threading
from datetime import datetime
from pathlib import Path

logger = logging.getLogger("relay.transcricoes.live")


class NoAudioAvailable(Exception):
    pass


class AlreadyRecording(Exception):
    pass


class NotRecording(Exception):
    pass


class LiveRecorder:
    """Guarda no máximo uma RecordingSession ativa (thread-safe)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._session = None
        self._started_at: datetime | None = None
        self._title = ""
        self._project_id: int | None = None
        self._person_id: int | None = None
        self._context_mode = "project"  # project | workshop | one_on_one

    def status(self) -> dict:
        with self._lock:
            recording = self._session is not None and self._session.is_recording
            from relay.recording_context import context_mode_of, resolve_context

            ctx = resolve_context(project_id=self._project_id, person_id=self._person_id,
                                  context_mode=self._context_mode)
            return {
                "recording": recording,
                "startedAt": self._started_at.isoformat() if recording and self._started_at else None,
                "title": self._title if recording else "",
                "projectId": self._project_id if recording else None,
                "personId": self._person_id if recording else None,
                "contextMode": context_mode_of(project_id=self._project_id,
                                               person_id=self._person_id) if recording else None,
                # campo canônico (P2): "none"|"project"|"person" — aliases acima mantidos.
                "context": ctx if recording else None,
            }

    def start(self, *, mic: bool = True, monitor: bool = True, title: str = "",
              project_id: int | None = None, person_id: int | None = None,
              context_mode: str = "", context: str | None = None) -> dict:
        from relay.transcricoes.audio import (
            RecordingSession,
            default_mic,
            default_monitor,
            parec_available,
        )

        with self._lock:
            if self._session is not None and self._session.is_recording:
                raise AlreadyRecording("Já existe uma gravação em andamento")
            if not parec_available():
                raise NoAudioAvailable("parec/pactl não encontrados (PipeWire/PulseAudio ausente?)")
            mic_src = default_mic() if mic else None
            mon_src = default_monitor() if monitor else None
            if mic_src is None and mon_src is None:
                raise NoAudioAvailable("Nenhuma fonte de áudio (mic/monitor) disponível")
            session = RecordingSession(mic_src, mon_src)
            session.start()  # levanta RuntimeError se nada abriu de verdade
            self._session = session
            self._started_at = datetime.utcnow()
            self._title = (title or "").strip()
            # 1:1 = conversa de carreira (sem projeto, com pessoa); workshop =
            # reunião sem projeto-alvo; sem projeto, o padrão é workshop.
            # Campo canônico (P2): context ∈ none|project|person; context_mode
            # é alias legado. IDs explícitos vencem o alias.
            from relay.recording_context import resolve_context

            ctx = resolve_context(project_id=project_id, person_id=person_id,
                                  context=context, context_mode=context_mode)
            if ctx == "person" and not person_id:
                ctx = "project" if project_id else "none"
            if ctx == "project" and not project_id:
                ctx = "none"
            self._context_mode = {"person": "one_on_one", "project": "project"}.get(ctx, "workshop")
            self._project_id = project_id if self._context_mode == "project" else None
            self._person_id = person_id if self._context_mode == "one_on_one" else None
            nome = None
            if self._person_id:
                from relay.db.models import Person, get_session

                s_nome = get_session()
                try:
                    pessoa = s_nome.get(Person, self._person_id)
                    nome = pessoa.name if pessoa else None
                finally:
                    s_nome.close()
            return {
                "recording": True,
                "startedAt": self._started_at.isoformat(),
                "mic": mic_src.description if mic_src else None,
                "monitor": mon_src.description if mon_src else None,
                "projectId": self._project_id,
                "personId": self._person_id,
                "personName": nome,
                "contextMode": self._context_mode,
                "context": {"one_on_one": "person", "project": "project"}.get(
                    self._context_mode, "none"),
            }

    def stop(self) -> dict:
        """Para, salva o WAV na pasta do workspace e cria o Recording. Devolve resumo."""
        from relay.config import get_active_workspace_id
        from relay.db.models import DATA_DIR, Recording, get_session

        with self._lock:
            session = self._session
            started_at = self._started_at
            title = self._title
            project_id = self._project_id
            person_id = self._person_id
            mode = self._context_mode
            self._session = None
            self._started_at = None
            self._title = ""
            self._project_id = None
            self._person_id = None
            self._context_mode = "project"
        if session is None or not session.is_recording:
            raise NotRecording("Nenhuma gravação em andamento")
        ws = get_active_workspace_id()
        out = DATA_DIR / "workspaces" / ws / "recordings" / f"rec-{datetime.now().strftime('%Y%m%d-%H%M%S')}.wav"
        try:
            path, duration = session.stop_and_save(out)
        except Exception as e:  # noqa: BLE001
            logger.warning("Falha ao salvar WAV: %s", e)
            raise
        pessoa_nome = None
        if person_id:
            from relay.db.models import Person

            s_nome = get_session()
            try:
                pessoa = s_nome.get(Person, person_id)
                pessoa_nome = pessoa.name if pessoa else None
            finally:
                s_nome.close()
        s = get_session()
        try:
            titulo = title or (f"1:1 {pessoa_nome}" if pessoa_nome else (
                f"Gravação {started_at.strftime('%d/%m %H:%M')}" if started_at else "Gravação"))
            row = Recording(
                title=titulo,
                duration=duration,
                audio_path=str(path),
                project_id=project_id,
                person_id=person_id,
                kind="one_on_one" if mode == "one_on_one" else "meeting",
            )
            s.add(row)
            s.commit()
            s.refresh(row)
            rec_id = row.id
        finally:
            s.close()
        return {"recording": False, "audioFile": str(path),
                "durationSec": round(duration, 1), "recordingId": rec_id}


# Instância do processo (sidecar e desktop compartilham o mesmo padrão).
live_recorder = LiveRecorder()
