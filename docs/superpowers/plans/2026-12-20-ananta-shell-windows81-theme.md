# Ananta Shell: temas, execução pura, animações e instalador

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Permitir rodar os contratos sem `systemd-run`/cgroup, centralizar tokens e contraste dos temas em `Looks.js`, entregar o estilo oficial **Windows 8.1 Revamped (Metro + Fluent)**, melhorar o movimento com base em outras shells e corrigir a detecção de distribuição do instalador quando `/etc/os-release` não está legível.

**Architecture:** O repositório concentra regras puras de aparência em `laboratorio/Looks.js` (validado por `test_looks.mjs`), usa estilos de sistema (`Looks.systems`) construídos sobre os skins existentes e já possui `contrastRatio`/`fitAccent`/`foregroundFor`. O movimento já tem `Motion.js` com curvas/tokens portados do end4-pC e wrappers `MotionNumber`/`MotionColor`. O instalador descobre a distribuição via `platform.freedesktop_os_release()` em `install_packages.py`, que hoje devolve vazio quando o arquivo é ilegível. Este plano: (1) adiciona `--puro` ao harness `testar-portabilidade.py`; (2) cria `themeTokens` e `resolveTileContrast` em `Looks.js`, com a paleta `metro`; (3) registra `system:windows81` e metadados públicos; (4) documenta o tema e o runner puro nos dois READMEs; (5) explora animações de outras shells (Caelestia e Noctalia, com snapshots fixados) e amplia `Motion.js` + migra controles ad-hoc para `MotionNumber`/`MotionColor`; (6) adiciona fallback de detecção de distribuição por gerenciador de pacotes confiável no instalador.

**Tech Stack:** Quickshell/QML, JavaScript puro em `Looks.js`/`Motion.js` testado com `node --test`, Python 3.11+ com `unittest` (`testar-portabilidade.py`, `shell_profile.py`, `install_packages.py`).

**Spec:** `README.pt-BR.md` e `README.md`, seções de roadmap: a seção 2.5 "Ananta para Windows" foi removida e o tema "Windows 8.1 Revamped (Metro + Fluent)" foi incluído em "Detalhes dos temas" e "Tema próprio da Ananta". O erro relatado no instalador é `"No supported package manager found"` ao rodar `./install` em aerynOS com `/etc/os-release` ilegível.

## Global Constraints

- Python 3.11+ e Node.js; não quebrar os entrypoints bilíngues existentes (`install`/`instalar`, `open.sh`/`abrir.sh`).
- Respeitar `XDG_STATE_HOME` e `XDG_CACHE_HOME`; nenhum teste de contrato pode rodar comandos de compositor do host.
- `Looks.js` continua sem `import`/`export`, I/O, timers, `process`, `fetch` ou código dinâmico; só JavaScript puro compatível com QML e `node:vm`.
- O tema é uma releitura Hyprland/Quickshell inspirada em Metro + Fluent, não um clone do Explorer ou do Win32.
- Cores-base oficiais do tema: claro `#eef2f6` (superfície) / `#14181f` (tinta) e escuro `#14181f` (superfície) / `#f3f5f8` (tinta); piso de contraste `4.5`.
- `testar-portabilidade.py` mantém o comportamento atual quando `--puro` não é usado; o modo `--puro` só aceita o modo `contrato` e não chama `systemd-run`, `safety()` nem `check_host_usr()`.
- `Motion.js` mantém `.pragma library`, não usa primitivas proibidas e preserva os valores exatos já existentes em `CURVES`/`TOKENS`; tokens novos respeitam `motion:false` (duração 0) e `animationSpeed` no intervalo 50..200.
- O instalador continua somente leitura na detecção: `install_packages.distro()` não executa comandos; no fallback só consulta `binaries.resolve(...)` em raiz confiável.

## Review Focus

- Acento quase branco ou quase preto colidindo com a tinta de um bloco/painel: `resolveTileContrast` deve devolver uma cor com contraste `>= 4.5` sem lançar exceção (teste em Task 2).
- Entradas inválidas ou skins desconhecidos em `themeTokens`: devem cair em um token válido (Material) em vez de produzir `undefined`/hex inválido (teste em Task 2).
- Combinações hostis do runner: `--puro` com `--render-node`, `--capturas` ou modo diferente de `contrato` devem sair com código 2 antes de executar qualquer comando; falha de um comando deve propagar o código de saída e interromper os seguintes (testes em Task 1).
- Exportar/importar perfil com `lookId: "system:windows81"` deve preservar a base pública; um `lookId` local desconhecido continua caindo em `"profile"` (teste em Task 3).
- Documentação e tradução defasadas: a seção Windows removida não pode voltar aos READMEs, o tema precisa aparecer nos dois idiomas e a nota do estilo precisa existir no catálogo de traduções (teste em Task 4 + `test_i18n.mjs`).
- `/etc/os-release` ilegível em aerynOS: `Inventory.scan()` deve detectar `moss` via `binaries.resolve("moss")`, montar pacotes aerynOS e não exibir `"No supported package manager found"`; com os-release dizendo `ID_LIKE=ubuntu`, deve mapear para `ubuntu` (teste em Task 6).
- Animação com movimento desligado ou velocidade extrema: tokens novos devem retornar 0/corrigir escala e os QML migrados não podem manter `Easing.OutCubic` ad-hoc (teste em Task 5).

---

### Task 1: Modo `--puro` em `testar-portabilidade.py`

**Files:**
- Modify: `testar-portabilidade.py` (`main`, novo helper perto de `commands`)
- Test: `laboratorio/tests/test_hyprland_lab.py`

**Interfaces:**
- Consumes: `commands("contrato")`, `HERE`, `LAB`, `subprocess`.
- Produces: função `run_pure() -> None` (executa em sequência os comandos de `commands("contrato")` com `cwd=LAB`, `stdin=subprocess.DEVNULL`, ambiente com `PYTHONPATH="tests"`, `PYTHONDONTWRITEBYTECODE="1"`, `LC_ALL="C.UTF-8"`, `LANG="C.UTF-8"`; levanta `SystemExit(returncode)` no primeiro comando com falha) e flag CLI `--puro`, válida somente com o modo posicional `contrato`.

- [ ] **Step 1: Write the failing tests**

Em `laboratorio/tests/test_hyprland_lab.py`, adicionar dois testes na classe `HyprlandLab`:

```python
    def test_pure_contract_skips_systemd_isolation_and_propagates_failure(self):
        with tempfile.NamedTemporaryFile() as lock, \
                patch.object(entry,"HERE",Path(lock.name)), \
                patch.object(entry,"safety",side_effect=AssertionError("safety called")), \
                patch.object(entry,"check_host_usr",side_effect=AssertionError("host called")), \
                patch.object(entry.subprocess,"run",return_value=SimpleNamespace(returncode=0)) as run, \
                patch.object(sys,"argv",["test","contrato","--puro"]):
            entry.main()
        calls=[call.args[0] for call in run.call_args_list]
        self.assertEqual(calls,[list(command) for command in entry.commands("contrato")])
        for argv in calls:
            self.assertNotIn("/usr/bin/systemd-run",argv)
        self.assertEqual(run.call_args_list[0].kwargs["cwd"],entry.LAB)
        self.assertEqual(run.call_args_list[0].kwargs["stdin"],entry.subprocess.DEVNULL)

        with tempfile.NamedTemporaryFile() as lock, \
                patch.object(entry,"HERE",Path(lock.name)), \
                patch.object(entry.subprocess,"run",side_effect=[
                    SimpleNamespace(returncode=0),SimpleNamespace(returncode=7)
                ]) as run, \
                patch.object(sys,"argv",["test","contrato","--puro"]):
            with self.assertRaises(SystemExit) as ex:
                entry.main()
        self.assertEqual(ex.exception.code,7)
        self.assertEqual(run.call_count,2)

    def test_pure_rejects_host_or_non_contract_modes(self):
        for args in (["test","interface","--puro"],
                     ["test","contrato","--puro","--render-node","/dev/dri/renderD128"],
                     ["test","contrato","--puro","--capturas","shots"]):
            with self.subTest(args=args), patch.object(sys,"argv",["test",*args]), \
                    patch.object(entry.subprocess,"run") as start, \
                    contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as ex:
                    entry.main()
                self.assertEqual(ex.exception.code,2)
                start.assert_not_called()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -B -m unittest discover -s laboratorio/tests -p 'test_hyprland_lab.py' -v`
Expected: FAIL no novo teste (`unrecognized arguments: --puro` / `SystemExit` diferente de 0).

- [ ] **Step 3: Implement `run_pure` and `--puro`**

Em `testar-portabilidade.py`:
- Adicionar à criação do `argparse.ArgumentParser`:
  `parser.add_argument("--puro", action="store_true", help="Executa só o contrato sem systemd-run/cgroup.")`
- Logo depois de `args = parser.parse_args()`:
  ```python
  if args.puro and args.modo != "contrato":
      parser.error("--puro exige o modo contrato.")
  if args.puro and (args.isolado or args.render_node or args.capturas):
      parser.error("--puro não combina com opções de isolamento.")
  ```
- Adicionar helper:
  ```python
  def run_pure():
      env = dict(os.environ, PYTHONPATH="tests", PYTHONDONTWRITEBYTECODE="1",
                 LC_ALL="C.UTF-8", LANG="C.UTF-8")
      for command in commands("contrato"):
          result = subprocess.run(command, cwd=LAB, env=env, stdin=subprocess.DEVNULL)
          if result.returncode:
              raise SystemExit(result.returncode)
  ```
- Em `main()`, dentro do bloco `with HERE.open("rb") as lock:` logo após confirmar o `flock`, antes de calcular `modes`:
  ```python
  if args.puro:
      run_pure()
      return
  ```
  (A validação de combinações hostis já ocorreu antes do lock; `--puro` não delega ao `worker` nem chama `safety`/`check_host_usr`.)

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -B -m unittest discover -s laboratorio/tests -p 'test_hyprland_lab.py' -v`
Expected: PASS (todos os testes de `HyprlandLab`).

- [ ] **Step 5: Commit**

```bash
git add testar-portabilidade.py laboratorio/tests/test_hyprland_lab.py
git commit -m "test: add pure contract runner without host isolation"
```

---

### Task 2: Tokens de tema e guarda de contraste em `Looks.js`

**Files:**
- Modify: `laboratorio/Looks.js`
- Test: `laboratorio/tests/test_looks.mjs`

**Interfaces:**
- Consumes: `basePalette`, `barSkinColors`, `foregroundFor`, `fitAccent`, `hexMix`, `hexValid`, `contrastRatio`.
- Produces:
  - `themeTokens(skin: string, dark: boolean) -> {surface, surfaceContainer, ink, accent, accentText, corner, containerCorner, contrastMin}` — para `material`, `breeze`, `fluent`, `apple`, `yaru`, `metro`; skin desconhecido cai em `material`; `contrastMin` é sempre `4.5`; `accentText` é `foregroundFor(accent)`.
  - `resolveTileContrast(background: string, foreground: string, minimum?: number) -> string` — normaliza entradas inválidas (`background` inválido -> `foreground` se válido, senão `"#ffffff"`; `foreground` inválido -> `foregroundFor(background)`), usa `fitAccent(foreground, background, piso)` com piso `4.5` quando `minimum` não for número finito `> 1`.
  - `palette("metro", mode)` e `palette("metro")` (mode omitido = escuro) usando os tokens `metro`.

- [ ] **Step 1: Write the failing tests**

Adicionar em `laboratorio/tests/test_looks.mjs`:

```js
test("Tokens oficiais cobrem os skins, mantêm contraste e fixam a geometria Metro", ()=>{
    const skins = ["material","breeze","fluent","apple","yaru","metro"]
    for (const skin of skins) for (const dark of [false,true]) {
        const t = looks.themeTokens(skin,dark)
        for (const key of ["surface","surfaceContainer","ink","accent","accentText","corner","containerCorner","contrastMin"]) {
            assert.ok(Object.hasOwn(t,key), skin+" "+key)
        }
        for (const key of ["surface","surfaceContainer","ink","accent","accentText"])
            assert.match(t[key],/^#[0-9a-f]{6}$/i,skin+" "+key)
        assert.equal(t.contrastMin,4.5,skin)
        assert.ok(looks.contrastRatio(t.ink,t.surface) >= 4.5,skin+" ink")
        assert.ok(looks.contrastRatio(t.accentText,t.accent) >= 4.5,skin+" accentText")
        assert.ok(Number.isInteger(t.corner) && t.corner >= 0 && t.corner <= 28,skin+" corner")
        assert.ok(Number.isInteger(t.containerCorner) && t.containerCorner >= 0 && t.containerCorner <= 28,skin+" containerCorner")
    }
    const light = looks.themeTokens("metro",false)
    const dark = looks.themeTokens("metro",true)
    assert.equal(light.surface,"#eef2f6")
    assert.equal(light.ink,"#14181f")
    assert.equal(dark.surface,"#14181f")
    assert.equal(dark.ink,"#f3f5f8")
    assert.equal(light.corner,2)
    assert.equal(light.containerCorner,6)
    assert.equal(looks.themeTokens("fluent",false).surface,"#deebfa")
    assert.equal(looks.themeTokens("fluent",true).surface,"#202329")
    assert.equal(looks.themeTokens("desconhecido",false).surface,looks.themeTokens("material",false).surface)
    const metroDark = looks.palette("metro")
    assert.equal(metroDark.surface,"#14181f")
    assert.equal(metroDark.on_surface,"#f3f5f8")
    assert.equal(metroDark.primary,dark.accent)
    assert.equal(metroDark.on_primary,dark.accentText)
    assert.equal(looks.palette("metro","light").surface,"#eef2f6")
})

test("resolveTileContrast corrige acentos colidentes e aceita entradas inválidas", ()=>{
    for (const [bg,fg] of [["#f3f5f8","#f9fbd8"],["#14181f","#0b1424"],["#0067c0","#2d7fd3"]]) {
        const out = looks.resolveTileContrast(bg,fg)
        assert.ok(looks.contrastRatio(out,bg) >= 4.5,bg+" "+fg)
        assert.ok(looks.contrastRatio(looks.foregroundFor(out),out) >= 4.5)
    }
    assert.equal(looks.resolveTileContrast("#14181f","#f3f5f8"),"#f3f5f8")
    assert.equal(looks.resolveTileContrast("bad","#f3f5f8"),"#f3f5f8")
    assert.equal(looks.resolveTileContrast("bad","bad"),"#ffffff")
    assert.equal(looks.resolveTileContrast("#14181f","not-a-color"),looks.foregroundFor("#14181f"))
    for (const skin of ["material","breeze","fluent","apple","yaru"]) for (const dark of [false,true]) {
        const colors = looks.barSkinColors(skin,false,dark)
        assert.ok(looks.contrastRatio(colors.ink,colors.surface) >= 4.5,skin+" bar ink")
    }
})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `node --test --test-concurrency=1 laboratorio/tests/test_looks.mjs`
Expected: FAIL (`looks.themeTokens is not a function` / `looks.resolveTileContrast is not a function`).

- [ ] **Step 3: Implement tokens, contrast guard and `metro` palette in `laboratorio/Looks.js`**

- Perto de `namedPalettes`, declarar `const metroTokens = { light:{surface:"#eef2f6",surfaceContainer:"#f3f5f8",ink:"#14181f",accent:"#0067c0",corner:2,containerCorner:6}, dark:{surface:"#14181f",surfaceContainer:"#1d222b",ink:"#f3f5f8",accent:"#4cc2ff",corner:2,containerCorner:6} }` e `const skinCorners = {material:20,breeze:6,fluent:8,apple:11,yaru:12}`.
- Implementar `function themeTokens(skin, dark)`: normalizar `const key = ["material","breeze","fluent","apple","yaru","metro"].includes(skin) ? skin : "material"`; para `metro` usar `metroTokens[dark ? "dark" : "light"]`; para `material` usar `basePalette(dark ? "dark" : "light")` com `surface=p.surface`, `surfaceContainer=p.surface_container_highest`, `ink=p.on_surface`, `accent=p.primary`, `corner=20`; para os demais usar `barSkinColors(key,false,!!dark)` (`surface=surfaceContainer=colors.surface`, `ink=colors.ink`, `accent=colors.accent`, `corner=skinCorners[key]`). Sempre retornar `{...base, accentText:foregroundFor(base.accent), contrastMin:4.5}`.
- Implementar `function resolveTileContrast(background, foreground, minimum)` como descrito em Interfaces; usar `typeof minimum === "number" && Number.isFinite(minimum) && minimum > 1 ? minimum : 4.5`.
- Em `barSkinColors`, calcular `ink` como antes e retornar `{dark, surface, accent, ink: resolveTileContrast(surface, ink)}`.
- Em `palette(name, mode, primaryName, secondaryName)`, antes de `const values = namedPalettes[name]`, tratar `name === "metro"`: `const tone = mode === "light" ? "light" : "dark"; const t = themeTokens("metro", tone === "dark"); return {primary:t.accent, secondary:tone === "dark" ? "#c2d9ee" : "#4a6a8a", tertiary:tone === "dark" ? "#d6c0ff" : "#6b4ea8", primary_container:hexMix(t.surface,t.accent,tone === "dark" ? .30 : .22), on_primary:t.accentText, surface:t.surface, on_surface:t.ink, surface_container_highest:hexMix(t.surface,t.ink,tone === "dark" ? .16 : .12), source_color:t.accent}`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `node --test --test-concurrency=1 laboratorio/tests/test_looks.mjs`
Expected: PASS (todos os testes de `test_looks.mjs`).

- [ ] **Step 5: Commit**

```bash
git add laboratorio/Looks.js laboratorio/tests/test_looks.mjs
git commit -m "feat(theme): add official theme tokens and tile contrast guard"
```

---

### Task 3: Estilo oficial `system:windows81` (Windows 8.1 Revamped)

**Files:**
- Modify: `laboratorio/Looks.js` (`systems`, `systemLook`)
- Modify: `laboratorio/shell_profile.py` (`PUBLIC_BASES`)
- Modify: `laboratorio/SettingsProfiles.qml` (`names` em `showValue`)
- Modify: `laboratorio/Translations.js`
- Test: `laboratorio/tests/test_looks.mjs`, `laboratorio/tests/test_shell_profile.py`

**Interfaces:**
- Consumes: `palette("metro")`, `themeTokens("metro", true)` (Task 2), `systemLook(item, files, initialBars)`.
- Produces: entrada em `Looks.systems` com `key:"windows81"`, `name:"Windows 8.1 Revamped"`, `note:"Metro + Fluent  ·  blocos e acrílico"`, `icon:"grid_view"`, `theme:"fluent"`, `palette:"metro"`, `asset:"windows"`; `Looks.systemLook` passa a ler `palette(item.palette || item.theme)` e wallpaper de `files[item.asset || item.key] || files[item.key] || ""`.

- [ ] **Step 1: Write the failing tests**

Em `laboratorio/tests/test_looks.mjs`, atualizar o teste de estilos de sistema para 5 entradas e cobrir o novo estilo:

```js
test("Cinco estilos de sistema com grupos, fundos, controles e lançadores próprios",()=>{
    const expected = {
        plasma:["breeze","bottom","kickoff","off","off"],
        windows:["fluent","bottom","start","off","trash"],
        windows81:["fluent","bottom","grid","off","trash"],
        macos:["apple","top","launchpad","fixed","off"],
        ubuntu:["yaru","top","overview","fixed","home"]
    }
    assert.equal(looks.systems.length,5)
    for(const item of looks.systems) {
        const profile = looks.systemLook(item,paths,bars)
        const p = profile.data
        assert.equal(profile.id,"system:"+item.key)
        assert.equal(p.dockLayout,item.key==="ubuntu"?"bar":"compact")
        assert.deepEqual([p.barTheme,p.barEdge,p.launcherMode,p.dockMode,p.desktopIcon],expected[item.key])
        assert.equal(p.barTheme,p.controlsTheme)
        for(const field of ["wallpaperTheme","dashboardTheme","settingsTheme","switcherTheme","notificationsTheme","calendarTheme","lockTheme"])
            assert.equal(p[field],"auto",field)
        if (item.key!=="windows81") assert.equal(profile.backdrop.wallpaper,paths[item.key])
        assert.equal(looks.safeBackdrop(profile.backdrop).follow,false)
        assert.equal(Object.keys(profile.backdrop.colors).length,9)
        assert.deepEqual(local(looks.clean(p,ids)),local(p))
        assert.equal(p.widgetsVisible,false)
        assert.equal(looks.systemLook(item,{},bars).backdrop.wallpaper,"")
    }
    const win81 = looks.systems.find(item=>item.key==="windows81")
    const profile = looks.systemLook(win81,paths,bars)
    assert.equal(profile.name,"Windows 8.1 Revamped")
    assert.equal(profile.data.panelCurve,"square")
    assert.equal(profile.data.barRadius,0)
    assert.equal(profile.backdrop.wallpaper,paths.windows)
    assert.equal(profile.backdrop.colors.primary,looks.themeTokens("metro",true).accent)
    assert.equal(profile.backdrop.colors.surface,"#14181f")
    assert.equal(looks.systemLook(win81,{windows:"/only-windows.png"},bars).backdrop.wallpaper,"/only-windows.png")
})
```

Em `laboratorio/tests/test_shell_profile.py`, adicionar na classe `ShellProfileTests`:

```python
    def test_windows81_is_a_public_base_style(self):
        self.assertEqual(sp.PUBLIC_BASES["system:windows81"], "Windows 8.1 Revamped")
        self._seed_shell({"lookId":"system:windows81"})
        path = Path(sp.export_profile("Win81", include_assets=False)["path"])
        self.assertEqual(tomllib.loads(path.read_text())["meta"]["base"], "system:windows81")
        self._seed_shell({"lookId":"custom:pessoal"})
        other = Path(sp.export_profile("Outro", include_assets=False)["path"])
        self.assertEqual(tomllib.loads(other.read_text())["meta"]["base"], "profile")
```

- [ ] **Step 2: Run tests to verify they fail**

Run:
`node --test --test-concurrency=1 laboratorio/tests/test_looks.mjs`
`python3 -B -m unittest discover -s laboratorio/tests -p 'test_shell_profile.py' -v`
Expected: FAIL (`looks.systems.length` 4 != 5; `windows81` ausente; `PUBLIC_BASES` sem a chave).

- [ ] **Step 3: Implement the `windows81` system look and public base metadata**

Em `laboratorio/Looks.js`:
- Adicionar ao array `systems`, após `windows`:
  ```js
  {key:"windows81",name:"Windows 8.1 Revamped",note:"Metro + Fluent  ·  blocos e acrílico",icon:"grid_view",
      theme:"fluent",palette:"metro",asset:"windows",
      options:{barEdge:"bottom",barStyle:"flush",barHeight:44,barMargin:0,barAlpha:94,barRadius:0,barBorder:true,
          panelCurve:"square",panelTone:"glass",panelAlpha:95,dockMode:"off",desktopIcon:"trash",
          launcherMode:"grid",lockClock:"wide",widgetLayout:"canvas",artShape:"square",widgetScale:95,
          groups:[["spaces"],["menu","dock","search"],["weather","controls","agenda"]]}},
  ```
- Em `systemLook(item, files, initialBars)`: trocar `const wallpaper = files[item.key] || ""` por `const wallpaper = files[item.asset || item.key] || files[item.key] || ""` e `colors:palette(item.theme)` por `colors:palette(item.palette || item.theme)`.
- Em `laboratorio/shell_profile.py`, adicionar `"system:windows81": "Windows 8.1 Revamped"` em `PUBLIC_BASES`.
- Em `laboratorio/SettingsProfiles.qml`, adicionar `"system:windows81":"Windows 8.1 Revamped"` ao objeto `names` de `showValue` (junto a `"system:windows":"Windows 11"`).
- Em `laboratorio/Translations.js`, adicionar em ordem alfabética a chave `"Metro + Fluent  ·  blocos e acrílico": "Metro + Fluent  ·  tiles and acrylic",` (sem acentos no texto inglês).

- [ ] **Step 4: Run tests to verify they pass**

Run:
`node --test --test-concurrency=1 laboratorio/tests/test_looks.mjs laboratorio/tests/test_i18n.mjs`
`python3 -B -m unittest discover -s laboratorio/tests -p 'test_shell_profile.py' -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add laboratorio/Looks.js laboratorio/shell_profile.py laboratorio/SettingsProfiles.qml laboratorio/Translations.js laboratorio/tests/test_looks.mjs laboratorio/tests/test_shell_profile.py
git commit -m "feat(theme): add Windows 8.1 Revamped official style"
```

---

### Task 4: READMEs, runner puro e teste de contrato das docs

**Files:**
- Modify: `README.pt-BR.md`, `README.md`
- Test: `laboratorio/tests/test_ui_release.py`

**Interfaces:**
- Consumes: nome do estilo `Windows 8.1 Revamped`, cores `#eef2f6`/`#14181f`, comando `python3 testar-portabilidade.py contrato --puro`.
- Produces: textos nos dois READMEs e teste `test_readmes_...` em `UiTest`.

- [ ] **Step 1: Write the failing test**

Adicionar na classe `UiTest` de `laboratorio/tests/test_ui_release.py`:

```python
    def test_readmes_drop_windows_roadmap_and_document_windows81_theme(self):
        pt = (LAB.parent / "README.pt-BR.md").read_text(encoding="utf-8")
        en = (LAB.parent / "README.md").read_text(encoding="utf-8")
        for text in (pt, en):
            self.assertNotIn("### 2.5. Ananta", text)
            self.assertNotIn("quickshell-windows", text)
            self.assertIn("Windows 8.1 Revamped", text)
            self.assertIn("#eef2f6", text)
            self.assertIn("#14181f", text)
            self.assertIn("contrato --puro", text)
        self.assertIn("Metro + Fluent", pt)
        self.assertIn("Metro + Fluent", en)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -B -m unittest discover -s laboratorio/tests -p 'test_ui_release.py' -v`
Expected: FAIL (READMEs ainda não têm o parágrafo do tema nem o comando `contrato --puro`).

- [ ] **Step 3: Update both READMEs**

- `README.pt-BR.md`, seção **Personalização** (depois do parágrafo de **Experimente um estilo**): adicionar
  `**Windows 8.1 Revamped (Metro + Fluent).** Em **Estilos**, escolha o estilo de sistema **Windows 8.1 Revamped**. Ele combina blocos de cantos retos e acento azul do Metro com superfícies translúcidas do Fluent, nos tons claros (#eef2f6) e escuros (#14181f). É uma releitura para Hyprland/Quickshell, não um clone do Explorer ou do Win32.`
- `README.md`, seção **Make it yours** (depois do parágrafo de **Try a preset**): adicionar
  `**Windows 8.1 Revamped (Metro + Fluent).** In **Styles**, choose the **Windows 8.1 Revamped** system style. It pairs sharp Metro tiles and a blue accent with translucent Fluent surfaces in light (#eef2f6) and dark (#14181f) tones. It is a Hyprland/Quickshell reinterpretation, not an Explorer or Win32 clone.`
- Nas seções de testes (`<details>` "Onde ficam os ajustes e como rodar os testes" / "Where settings live and how to run the tests"), adicionar uma linha de comando:
  `python3 testar-portabilidade.py contrato --puro`
  com uma frase curta explicando que roda os contratos sem `systemd-run`, cgroup ou GPU (use "rodar os contratos sem systemd-run, cgroup ou GPU" / "run the contracts without systemd-run, cgroup or GPU").

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -B -m unittest discover -s laboratorio/tests -p 'test_ui_release.py' -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add README.md README.pt-BR.md laboratorio/tests/test_ui_release.py
git commit -m "docs: document Windows 8.1 Revamped and pure contract runner"
```

---

### Task 5: Pesquisa de movimento e tokens expressivos de outras shells

**Files:**
- Create: `docs/superpowers/notes/2026-12-20-motion-research.md`
- Modify: `laboratorio/Motion.js`
- Modify: `laboratorio/AppDock.qml`, `laboratorio/AppStrip.qml`, `laboratorio/ConnectionPicker.qml`, `laboratorio/ShellTip.qml`
- Test: `laboratorio/tests/test_motion.mjs`

**Interfaces:**
- Consumes: `Motion.CURVES`, `Motion.TOKENS`, `Motion.ms`, `Motion.curveFor`, `Motion.runsToEnd`, `Motion.scaled`; wrappers QML `MotionNumber`/`MotionColor`.
- Produces:
  - Curvas novas em `Motion.CURVES`: `expressiveFastEffects: [0.31, 0.94, 0.34, 1, 1, 1]` e `expressiveSlowEffects: [0.34, 0.88, 0.34, 1, 1, 1]` (Caelestia, commit `2b5eb204`).
  - Tokens novos em `Motion.TOKENS`: `standardSmall:{ms:200,curve:"standardDecel"}`, `standardNormal:{ms:400,curve:"standard",runToEnd:true}`, `standardLarge:{ms:600,curve:"standard",runToEnd:true}`, `standardExtraLarge:{ms:1000,curve:"standard",runToEnd:true}`, `expressiveFastEffects:{ms:150,curve:"expressiveFastEffects",runToEnd:true}`, `expressiveSlowEffects:{ms:300,curve:"expressiveSlowEffects",runToEnd:true}`.
  - Migração dos `Behavior`s ad-hoc de `AppDock.qml`, `AppStrip.qml`, `ConnectionPicker.qml` e `ShellTip.qml` para `MotionNumber`/`MotionColor`, preservando as durações-base atuais (`base: 120`, `140`, `145`, `180`, `240`, `130`, `105`/`115`) e trocando `Easing.OutCubic` pelas curvas tokenizadas (`standardDecel`/`expressiveDefaultSpatial`/`expressiveFastEffects`).

- [ ] **Step 1: Write the research note and failing tests**

Criar `docs/superpowers/notes/2026-12-20-motion-research.md` com fontes fixadas (não alterar nada fora do repositório):
- `caelestia-dots/shell` commit `2b5eb204`: `components/Anim.qml` (enum de tipos, durações padrão 200/400/600/1000ms; espaciais 350/500/650ms; efeitos expressivos 150/200/300ms) e `plugin/src/Caelestia/Config/tokens.hpp` (curvas `emphasized`, `standard*`, `expressiveFastSpatial`, `expressiveDefaultSpatial`, `expressiveSlowSpatial`, e as três `expressive*Effects` incluindo `expressiveFastEffects` e `expressiveSlowEffects`).
- `noctalia-dev/noctalia-shell` commit `e56a9db5`: `Commons/Style.qml` (escada 75/150/300/450/750ms dividida por `animationSpeed`, duração zero quando animação desligada ou em modo desempenho; transições de UI com `OutCubic`/`InCubic` pareadas).
- Decisão de adaptação: manter `Motion.js` como fonte única (sem flag própria como Noctalia; usar `prefs.motion`/`animationSpeed` já existentes), adicionar as curvas/tokens ausentes do Caelestia e migrar Behaviors manuais para os wrappers `MotionNumber`/`MotionColor`.

Atualizar as constantes esperadas `CURVES` e `TOKENS` no topo de `laboratorio/tests/test_motion.mjs` com as duas curvas e os seis tokens acima e adicionar:

```js
test("Novos tokens seguem Caelestia e respeitam movimento e velocidade", () => {
    assert.deepEqual(plain(motion.curve("expressiveFastEffects")), [0.31, 0.94, 0.34, 1, 1, 1])
    assert.deepEqual(plain(motion.curve("expressiveSlowEffects")), [0.34, 0.88, 0.34, 1, 1, 1])
    assert.equal(motion.ms("standardSmall", {animationSpeed: 200}), 100)
    assert.equal(motion.ms("standardSmall", {animationSpeed: 50}), 400)
    assert.equal(motion.ms("standardExtraLarge", {animationSpeed: 50}), 2000)
    assert.equal(motion.ms("expressiveFastEffects", {animationSpeed: 200}), 75)
    assert.equal(motion.ms("expressiveSlowEffects", {animationSpeed: 200}), 150)
    assert.deepEqual(plain(motion.token("standardNormal")), {ms: 400, curve: "standard", runToEnd: true})
    for (const name of ["standardSmall", "standardNormal", "standardLarge", "standardExtraLarge",
        "expressiveFastEffects", "expressiveSlowEffects"]) {
        assert.ok(motion.curveFor(name, "", "standard"), name)
        assert.equal(motion.ms(name, {motion: false}), 0, name)
    }
})

test("Superfícies principais usam MotionNumber/MotionColor em vez de OutCubic ad-hoc", () => {
    for (const file of ["AppDock.qml", "AppStrip.qml", "ConnectionPicker.qml", "ShellTip.qml"]) {
        const qml = readFileSync(new URL("../" + file, import.meta.url), "utf8")
        assert.doesNotMatch(qml, /Easing\.OutCubic/, file)
        assert.match(qml, /Motion(?:Number|Color)/, file)
    }
    const note = readFileSync(new URL("../../docs/superpowers/notes/2026-12-20-motion-research.md", import.meta.url), "utf8")
    for (const needle of ["caelestia-dots/shell", "2b5eb204", "noctalia-dev/noctalia-shell", "e56a9db5",
        "expressiveFastEffects", "75/150/300/450/750"]) assert.ok(note.includes(needle), needle)
})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `node --test --test-concurrency=1 laboratorio/tests/test_motion.mjs`
Expected: FAIL (nota ausente, `CURVES`/`TOKENS` sem as chaves novas e QML ainda com `Easing.OutCubic`).

- [ ] **Step 3: Implement motion tokens and migrate the four QML surfaces**

- Em `laboratorio/Motion.js`, adicionar as duas curvas e os seis tokens em `CURVES`/`TOKENS` sem alterar os valores existentes.
- Em `laboratorio/AppDock.qml`, substituir os cinco `Behavior`s manuais:
  - `scale` e `y` (240ms) -> `MotionNumber { prefs: dock.prefs; base: 240; curveName: "expressiveDefaultSpatial" }`
  - `x` e `y` (180ms) -> `MotionNumber { prefs: dock.prefs; base: 180; curveName: "standardDecel" }`
  - `opacity` (130ms) -> `MotionNumber { prefs: dock.prefs; base: 130; curveName: "standardDecel" }`
- Em `laboratorio/AppStrip.qml`, substituir `Behavior on width` (120ms) por `MotionNumber { prefs: strip.prefs; base: 120; curveName: "standardDecel" }` e `Behavior on scale`/`y` (145ms) por `MotionNumber { prefs: strip.prefs; base: 145; curveName: "expressiveDefaultSpatial" }`.
- Em `laboratorio/ConnectionPicker.qml`, substituir o `Behavior on color` (120ms) do toggle por `MotionColor { prefs: picker.prefs; base: 120; curveName: "standardDecel" }` e o `Behavior on x` (140ms) do knob por `MotionNumber { prefs: picker.prefs; base: 140; curveName: "expressiveDefaultSpatial" }`.
- Em `laboratorio/ShellTip.qml`, substituir o `Behavior on fade` por:
  ```qml
  Behavior on fade {
      id: fadeBehavior
      MotionNumber {
          prefs: root.host?.profile
          base: fadeBehavior.targetValue > 0 ? 105 : 115
          curveName: "expressiveFastEffects"
      }
  }
  ```

- [ ] **Step 4: Run tests to verify they pass**

Run: `node --test --test-concurrency=1 laboratorio/tests/test_motion.mjs`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add docs/superpowers/notes/2026-12-20-motion-research.md laboratorio/Motion.js laboratorio/AppDock.qml laboratorio/AppStrip.qml laboratorio/ConnectionPicker.qml laboratorio/ShellTip.qml laboratorio/tests/test_motion.mjs
git commit -m "feat(motion): adopt cross-shell expressive motion tokens"
```

---

### Task 6: Instalador detecta gerenciador quando `/etc/os-release` está ilegível

**Files:**
- Modify: `laboratorio/install_packages.py` (`distro`)
- Test: `laboratorio/tests/test_installer.py`

**Interfaces:**
- Consumes: `platform.freedesktop_os_release()`, `binaries.resolve(name)`, `MANAGERS`.
- Produces: `distro() -> str` que lê `ID`/`ID_LIKE` (minúsculas, com aliases `endeavouros`/`cachyos`/`manjaro`/`garuda` -> `arch` e `aeryn` -> `aerynos`), e em caso de `OSError`/ID desconhecido consulta, em ordem, `binaries.resolve("moss")` -> `aerynos`, `"pacman"` -> `arch`, `"dnf"` -> `fedora`, `"apt-get"` -> `ubuntu`; sem nenhum deles, retorna o ID (ou `""`).

- [ ] **Step 1: Write the failing tests**

Adicionar em `laboratorio/tests/test_installer.py`:

```python
class DistroDetectionTests(unittest.TestCase):
    def detected(self, release=None, error=None, available=()):
        resolver = lambda name: "/usr/bin/" + name if name in available else None
        if error is not None:
            context = patch.object(pkgs.platform, "freedesktop_os_release", side_effect=error)
        else:
            context = patch.object(pkgs.platform, "freedesktop_os_release", return_value=release or {})
        with context, patch.object(pkgs.binaries, "resolve", side_effect=resolver):
            return pkgs.distro()

    def test_distro_reads_id_and_id_like_before_fallback(self):
        self.assertEqual(self.detected({"ID":"aerynos"}), "aerynos")
        self.assertEqual(self.detected({"ID":"AERYNOS"}), "aerynos")
        self.assertEqual(self.detected({"ID":"endeavouros"}), "arch")
        self.assertEqual(self.detected({"ID":"cachyos"}), "arch")
        self.assertEqual(self.detected({"ID":"pop","ID_LIKE":"ubuntu debian"}), "ubuntu")
        self.assertEqual(self.detected({"ID":"unknown","ID_LIKE":"rhel fedora"}), "fedora")

    def test_distro_falls_back_to_trusted_package_manager_when_unreadable(self):
        for manager, expected in (("moss","aerynos"),("pacman","arch"),("dnf","fedora"),("apt-get","ubuntu")):
            with self.subTest(manager=manager):
                self.assertEqual(self.detected(error=PermissionError, available={manager}), expected)
        self.assertEqual(self.detected(error=PermissionError, available=set()), "")

    def test_inventory_plans_aerynos_without_readable_os_release(self):
        with patch.object(pkgs.platform,"freedesktop_os_release",side_effect=PermissionError), \
             patch.object(pkgs.binaries,"resolve",side_effect=lambda name: "/usr/bin/moss" if name=="moss" else None), \
             patch.object(pkgs,"installed",return_value={"python"}), \
             patch.object(pkgs,"_programs",return_value=set()), \
             patch.object(pkgs,"_extra_candidates",return_value=set()):
            inv = pkgs.Inventory.scan()
        self.assertEqual(inv.os_id, "aerynos")
        plan = inv.plan(pkgs.DEFAULT)
        self.assertEqual(plan["distribution"], "aerynOS")
        self.assertEqual(plan["command"][:3], ["moss", "pkg", "add"])
        self.assertFalse(plan["blockers"])
        self.assertIn("quickshell", plan["packages"])
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -B -m unittest discover -s laboratorio/tests -p 'test_installer.py' -v`
Expected: FAIL (`distro()` retorna `""` em `PermissionError` e `Inventory.scan()` não acha `moss`).

- [ ] **Step 3: Implement `distro()` fallback**

Em `laboratorio/install_packages.py`, adicionar perto de `MANAGERS`:
```python
DISTRO_ALIASES = {"endeavouros": "arch", "cachyos": "arch", "manjaro": "arch", "garuda": "arch",
                  "aeryn": "aerynos"}
MANAGER_PROBES = (("moss", "aerynos"), ("pacman", "arch"), ("dnf", "fedora"), ("apt-get", "ubuntu"))
```
Reescrever `distro()`:
```python
def distro():
    try:
        info = platform.freedesktop_os_release()
    except OSError:
        info = {}
    value = str(info.get("ID", "")).strip().lower()
    value = DISTRO_ALIASES.get(value, value)
    if value in MANAGERS:
        return value
    for candidate in str(info.get("ID_LIKE", "")).lower().split():
        candidate = DISTRO_ALIASES.get(candidate, candidate)
        if candidate in MANAGERS:
            return candidate
    for executable, os_id in MANAGER_PROBES:
        if binaries.resolve(executable):
            return os_id
    return value
```

- [ ] **Step 4: Run tests to verify they pass**

Run:
`python3 -B -m unittest discover -s laboratorio/tests -p 'test_installer.py' -v`
`python3 -B -m unittest discover -s laboratorio/tests -p 'test_installer_terminal.py' -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add laboratorio/install_packages.py laboratorio/tests/test_installer.py
git commit -m "fix(installer): detect package manager when os-release is unreadable"
```

---

## Final verification (whole plan)

Run, from the repository root:

```sh
python3 -B -m unittest discover -s laboratorio/tests -p 'test_hyprland_lab.py' -v
node --test --test-concurrency=1 laboratorio/tests/test_looks.mjs laboratorio/tests/test_i18n.mjs
node --test --test-concurrency=1 laboratorio/tests/test_motion.mjs
python3 -B -m unittest discover -s laboratorio/tests -p 'test_shell_profile.py' -v
python3 -B -m unittest discover -s laboratorio/tests -p 'test_ui_release.py' -v
python3 -B -m unittest discover -s laboratorio/tests -p 'test_installer.py' -v
python3 testar-portabilidade.py contrato --puro
```

Expected: todos os comandos terminam com código 0; `contrato --puro` executa a suíte de contrato sem `systemd-run`.
