#!/usr/bin/env python3
"""Gera catalogo.json a partir de plataformas.json e do histórico do Git (--follow)."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import glob
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unicodedata

IGNORED_HTML = {"index.html", "instalar.html"}
IGNORED_DIRS = {".git", "tools", "icons", "assets", "__pycache__", "node_modules"}


def find_git_executable(explicit_path: str | None = None) -> str:
    """Localiza o executável do Git no PATH ou em instalações comuns no Windows."""
    if explicit_path:
        if Path(explicit_path).is_file():
            return explicit_path
        raise FileNotFoundError(f"Executável do Git informado não existe: {explicit_path}")

    on_path = shutil.which("git")
    if on_path:
        return on_path

    if os.name == "nt":
        candidates: list[str] = []
        local_app = os.environ.get("LOCALAPPDATA", "")
        if local_app:
            pattern = str(Path(local_app) / "GitHubDesktop" / "app-*" / "resources" / "app" / "git" / "cmd" / "git.exe")
            candidates.extend(sorted(glob.glob(pattern), reverse=True))
        program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
        program_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        user_profile = os.environ.get("USERPROFILE", "")
        candidates.extend([
            str(Path(program_files) / "Git" / "cmd" / "git.exe"),
            str(Path(program_files) / "Git" / "bin" / "git.exe"),
            str(Path(program_files_x86) / "Git" / "cmd" / "git.exe"),
            str(Path(user_profile) / "scoop" / "shims" / "git.exe") if user_profile else "",
        ])
        for candidate in candidates:
            if candidate and Path(candidate).is_file():
                return candidate

    raise FileNotFoundError(
        "Não foi possível localizar o executável 'git'. Adicione o Git ao PATH ou passe --git."
    )


def run_git(git_exe: str, repo_root: Path, args: list[str]) -> bytes:
    """Executa um comando Git na raiz do repositório."""
    proc = subprocess.run(
        [git_exe, "-c", "core.quotepath=false", *args],
        cwd=repo_root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"Erro ao executar git {' '.join(args)}: {err}")
    return proc.stdout


def resolve_repo_root(git_exe: str, start_dir: Path) -> tuple[Path, bool]:
    """Resolve a raiz do repositório Git a partir de start_dir, com fallback seguro."""
    probe_dir = start_dir if start_dir.is_dir() else Path.cwd()
    proc = subprocess.run(
        [git_exe, "-c", "core.quotepath=false", "rev-parse", "--show-toplevel"],
        cwd=probe_dir,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if proc.returncode == 0:
        top = proc.stdout.decode("utf-8", errors="strict").strip()
        if top:
            return Path(top).resolve(), True
    if start_dir.is_dir():
        return start_dir.resolve(), False
    return Path(__file__).resolve().parent.parent, False


def has_git_commits(git_exe: str, repo_root: Path) -> bool:
    """Retorna True se o repositório Git possuir ao menos um commit em HEAD."""
    proc = subprocess.run(
        [git_exe, "rev-parse", "--verify", "HEAD"],
        cwd=repo_root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    return proc.returncode == 0


def get_tracked_files(git_exe: str, repo_root: Path) -> list[str]:
    """Obtém os arquivos rastreados via git ls-files preservando maiúsculas e minúsculas."""
    raw = run_git(git_exe, repo_root, ["ls-files", "-z"])
    return [p.decode("utf-8", errors="strict") for p in raw.split(b"\x00") if p]


def list_working_tree_html(repo_root: Path) -> list[str]:
    """Lista arquivos .html do working tree excluindo páginas de sistema e pastas auxiliares."""
    found: list[str] = []
    for root, dirs, files in os.walk(repo_root):
        dirs[:] = [d for d in dirs if d not in IGNORED_DIRS and not d.startswith(".")]
        rel_root = Path(root).relative_to(repo_root)
        for name in files:
            if not name.lower().endswith(".html"):
                continue
            rel = (rel_root / name).as_posix() if str(rel_root) != "." else name
            if rel in IGNORED_HTML:
                continue
            found.append(rel)
    return sorted(found)


def resolve_disk_exact_case(repo_root: Path, rel_path: str) -> str | None:
    """Confere a grafia exata de um caminho relativo no sistema de arquivos."""
    parts = Path(rel_path).parts
    cur = repo_root
    exact_parts: list[str] = []
    for part in parts:
        if not cur.is_dir():
            return None
        entries = os.listdir(cur)
        if part in entries:
            exact_parts.append(part)
            cur = cur / part
        else:
            matches = [e for e in entries if e.lower() == part.lower()]
            if matches:
                exact_parts.append(matches[0])
                cur = cur / matches[0]
            else:
                return None
    return Path(*exact_parts).as_posix() if cur.is_file() else None


def get_git_dates(
    git_exe: str,
    repo_root: Path,
    arquivo: str,
    has_commits: bool | None = None,
) -> tuple[str, str, bool]:
    """Obtém (adicionadoEm, atualizadoEm, usou_fallback_mtime) usando git log --follow."""
    if has_commits is None:
        has_commits = has_git_commits(git_exe, repo_root)

    if has_commits:
        proc = subprocess.run(
            [git_exe, "-c", "core.quotepath=false", "log", "--follow", "--format=%aI", "--", arquivo],
            cwd=repo_root,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        if proc.returncode == 0:
            lines = [ln.strip() for ln in proc.stdout.decode("utf-8", errors="strict").splitlines() if ln.strip()]
            if lines:
                atualizado_em = lines[0]
                adicionado_em = lines[-1]
                return adicionado_em, atualizado_em, False
        else:
            err = proc.stderr.decode("utf-8", errors="replace").strip()
            unborn_markers = ("does not have any commits yet", "bad default revision")
            if not any(marker in err.lower() for marker in unborn_markers):
                raise RuntimeError(f"Erro ao executar git log --follow --format=%aI -- {arquivo}: {err}")

    mtime = (repo_root / arquivo).stat().st_mtime
    iso_mtime = datetime.fromtimestamp(mtime).astimezone().isoformat(timespec="seconds")
    return iso_mtime, iso_mtime, True


def pick_field(entry: dict, *keys: str, required: bool = True):
    """Lê campo aceitando grafias alternativas (ex.: título / titulo)."""
    for k in keys:
        if k in entry and entry[k] is not None:
            return entry[k]
    if required:
        raise KeyError(f"Campo obrigatório ausente ({' / '.join(keys)}) na entrada: {entry}")
    return None


def normalize_sort_key(text: str) -> str:
    """Chave de ordenação alfabética sem distinção de maiúsculas ou acentos."""
    nfd = unicodedata.normalize("NFD", text.casefold())
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")


def is_novidade(adicionado_em: str, dias_novidade: int, agora_utc: datetime) -> bool:
    """Retorna True se o conteúdo foi adicionado dentro dos últimos N dias (inclusivo)."""
    dt = datetime.fromisoformat(adicionado_em)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    local_today = agora_utc.astimezone(dt.tzinfo).date()
    delta_days = (local_today - dt.date()).days
    return delta_days <= dias_novidade


def main() -> int:
    parser = argparse.ArgumentParser(description="Atualiza catalogo.json a partir de plataformas.json.")
    parser.add_argument("--entrada", default="plataformas.json", help="Arquivo de entrada (padrão: plataformas.json).")
    parser.add_argument("--saida", default=None, help="Arquivo de saída (padrão: catalogo.json na raiz do repositório).")
    parser.add_argument("--dias-novidade", type=int, default=None, help="Janela em dias para marcar novidade.")
    parser.add_argument("--git", default=None, help="Caminho explícito para o executável git.")
    parser.add_argument(
        "--estrito",
        action="store_true",
        help="Falha com código de saída diferente de zero se houver arquivos .html fora do catálogo.",
    )
    args = parser.parse_args()

    cwd = Path.cwd()
    script_repo_root = Path(__file__).resolve().parent.parent
    entrada_path = (cwd / args.entrada).resolve()
    if not entrada_path.is_file():
        fallback_entrada = (script_repo_root / args.entrada).resolve()
        if fallback_entrada.is_file():
            entrada_path = fallback_entrada

    if not entrada_path.is_file():
        print(f"[ERRO] Arquivo de entrada não encontrado: {entrada_path}", file=sys.stderr)
        return 1

    try:
        raw_cfg = json.loads(entrada_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"[ERRO] JSON inválido em {entrada_path}: {exc}", file=sys.stderr)
        return 1

    if not isinstance(raw_cfg, dict) or not isinstance(raw_cfg.get("plataformas"), list):
        print("[ERRO] plataformas.json deve ser um objeto com a lista 'plataformas'.", file=sys.stderr)
        return 1

    dias_novidade = args.dias_novidade if args.dias_novidade is not None else int(raw_cfg.get("diasNovidade", 14))
    if dias_novidade < 0:
        print("[ERRO] diasNovidade não pode ser negativo.", file=sys.stderr)
        return 1

    git_exe = find_git_executable(args.git)
    repo_root, is_git_repo = resolve_repo_root(git_exe, entrada_path.parent)
    saida_path = (cwd / args.saida).resolve() if args.saida is not None else (repo_root / "catalogo.json").resolve()

    warnings: list[str] = []
    if is_git_repo:
        tracked_files = get_tracked_files(git_exe, repo_root)
        has_commits = has_git_commits(git_exe, repo_root)
        if not has_commits:
            warnings.append(
                "Repositório Git ainda não possui commits em HEAD; usando data de modificação do arquivo como reserva."
            )
    else:
        tracked_files = []
        has_commits = False
        warnings.append(
            f"Pasta '{repo_root}' não é um repositório Git; usando arquivos locais e data de modificação como reserva."
        )

    tracked_set = set(tracked_files)
    tracked_lower_map = {f.lower(): f for f in tracked_files}

    working_html = list_working_tree_html(repo_root)
    tracked_html = [f for f in tracked_files if f.lower().endswith(".html") and f not in IGNORED_HTML]
    all_repo_html = sorted(set(working_html) | set(tracked_html))

    catalog_entries = raw_cfg["plataformas"]
    seen_files: set[str] = set()
    catalog_filenames: set[str] = set()
    errors: list[str] = []

    agora_utc = datetime.now(timezone.utc)
    published: list[dict] = []

    for idx, item in enumerate(catalog_entries, start=1):
        if not isinstance(item, dict):
            errors.append(f"Entrada #{idx} não é um objeto JSON.")
            continue

        try:
            arquivo = str(pick_field(item, "arquivo")).strip()
            titulo = str(pick_field(item, "título", "titulo")).strip()
            modulo = str(pick_field(item, "módulo", "modulo")).strip()
            disciplina = str(pick_field(item, "disciplina")).strip()
            ano = int(pick_field(item, "ano"))
            publicar = pick_field(item, "publicar")
        except (KeyError, ValueError, TypeError) as exc:
            errors.append(f"Entrada #{idx} inválida: {exc}")
            continue

        if not isinstance(publicar, bool):
            errors.append(f"Entrada '{arquivo}': 'publicar' deve ser booleano (true/false).")
            continue

        if arquivo in seen_files:
            errors.append(f"Entrada duplicada para '{arquivo}' em plataformas.json.")
            continue
        seen_files.add(arquivo)
        catalog_filenames.add(arquivo)

        if arquivo not in tracked_set:
            if arquivo.lower() in tracked_lower_map:
                actual = tracked_lower_map[arquivo.lower()]
                errors.append(
                    f"Divergência de maiúsculas/minúsculas em '{arquivo}': o Git rastreia '{actual}'."
                )
                continue
            disk_exact = resolve_disk_exact_case(repo_root, arquivo)
            if disk_exact is None:
                errors.append(f"Arquivo referenciado em plataformas.json não existe no repositório: '{arquivo}'.")
                continue
            if disk_exact != arquivo:
                errors.append(
                    f"Divergência de maiúsculas/minúsculas em '{arquivo}': no disco está '{disk_exact}'."
                )
                continue
            if is_git_repo:
                warnings.append(
                    f"Arquivo '{arquivo}' existe no disco, mas ainda não está rastreado pelo Git (use git add depois)."
                )
        elif not (repo_root / arquivo).is_file():
            errors.append(f"Arquivo '{arquivo}' está no índice do Git, mas falta no disco.")
            continue

        if not publicar:
            continue

        adicionado_em, atualizado_em, fallback = get_git_dates(
            git_exe, repo_root, arquivo, has_commits=has_commits
        )
        if fallback:
            warnings.append(
                f"Arquivo '{arquivo}' ainda não possui commits no histórico do Git; usando data de modificação do arquivo."
            )

        published.append({
            "arquivo": arquivo,
            "titulo": titulo,
            "modulo": modulo,
            "disciplina": disciplina,
            "ano": ano,
            "adicionadoEm": adicionado_em,
            "atualizadoEm": atualizado_em,
            "novidade": is_novidade(adicionado_em, dias_novidade, agora_utc),
        })

    uncatalogued = [f for f in all_repo_html if f not in catalog_filenames]
    for extra_html in uncatalogued:
        warnings.append(
            f"Arquivo .html fora de plataformas.json: '{extra_html}'. Adicione-o em plataformas.json (com publicar true ou false)."
        )

    for warn in warnings:
        print(f"[AVISO] {warn}", file=sys.stderr)

    if errors:
        for err in errors:
            print(f"[ERRO] {err}", file=sys.stderr)
        return 1

    if args.estrito and uncatalogued:
        print("[ERRO] Modo estrito ativado e há arquivos .html fora do catálogo.", file=sys.stderr)
        return 2

    # Ordenação: mais recente primeiro (atualizadoEm desc, adicionadoEm desc), desempate por título ascendente.
    published.sort(key=lambda e: normalize_sort_key(e["titulo"]))
    published.sort(
        key=lambda e: (
            datetime.fromisoformat(e["atualizadoEm"]).timestamp(),
            datetime.fromisoformat(e["adicionadoEm"]).timestamp(),
        ),
        reverse=True,
    )

    output_obj = {
        "geradoEm": agora_utc.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "diasNovidade": dias_novidade,
        "plataformas": published,
    }
    saida_path.write_text(json.dumps(output_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    try:
        saida_disp = saida_path.relative_to(repo_root)
    except ValueError:
        saida_disp = saida_path
    print(
        f"Catálogo atualizado em {saida_disp}: "
        f"{len(published)} plataforma(s) publicada(s), {len(warnings)} aviso(s)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
