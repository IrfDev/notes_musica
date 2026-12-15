#!/bin/bash
# Configura este clon del repositorio: el diff musical y el hook que protege los ocultos.
# Lo que esto escribe vive en .git/, que no se versiona: hay que correrlo una vez por máquina.
# Se puede volver a correr: no duplica nada.
set -e
RAIZ="$(git rev-parse --show-toplevel)"

# 1. Diff musical.
git config diff.musicxml.textconv "$RAIZ/_scripts/musicxml-limpio.py"
git config diff.musicxml.cachetextconv true
echo "Diff musical: 'git diff' sobre un .musicxml muestra la música, no la maquetación."
echo "  Para verlo en lenguaje musical:  ./_scripts/historial.py <partitura>"

# 2. Hook pre-commit: no deja borrar archivos ocultos (ver _scripts/hooks/pre-commit.py).
#    La lógica está versionada; aquí solo se escribe la llamada, que sí lleva bit de ejecución.
if [ -n "$(git config --get core.hooksPath)" ]; then
  echo "Aviso: core.hooksPath está puesto ($(git config --get core.hooksPath)); git no leerá .git/hooks." >&2
fi
HOOK="$(git rev-parse --absolute-git-dir)/hooks/pre-commit"
MARCA="# notes_musica: protege los ocultos"
if [ -e "$HOOK" ] && ! grep -qF "$MARCA" "$HOOK"; then
  echo "Ya hay otro $HOOK; no se toca. Revísalo y une los dos a mano." >&2
  exit 1
fi
mkdir -p "$(dirname "$HOOK")"
cat > "$HOOK" <<'EOF'
#!/bin/sh
# notes_musica: protege los ocultos
# Lo escribe _scripts/configurar-git.sh. La lógica vive en _scripts/hooks/pre-commit.py.
SCRIPT="$(git rev-parse --show-toplevel)/_scripts/hooks/pre-commit.py"
if [ ! -f "$SCRIPT" ]; then
  echo "pre-commit: falta $SCRIPT; no se hace el commit (git commit --no-verify lo salta)." >&2
  exit 1
fi
for py in python3 python; do
  command -v "$py" >/dev/null 2>&1 && exec "$py" "$SCRIPT"
done
echo "pre-commit: no encuentro python3; no se hace el commit (git commit --no-verify lo salta)." >&2
exit 1
EOF
chmod +x "$HOOK"
echo "Hook pre-commit: un commit que borre un archivo oculto se detiene y dice cuáles."
