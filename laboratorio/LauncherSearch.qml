pragma ComponentBehavior: Bound
import QtQml
import Quickshell
import "FileProvider.js" as Files
import "Calculate.js" as Calculate
import "SearchProviders.js" as Providers

// One provider instance for every presentation. No queries in IPC, history,
// dynamic commands or URL discovery. Effects happen only on explicit selection.
Scope {
    id: finder
    required property var tools
    readonly property var host:tools.host
    readonly property var prefs:tools.prefs
    readonly property var setup:prefs.setup || ({})
    readonly property var context:host.compositor
    readonly property bool blocked:!!tools.recording || !!host.guard?.locked || !!host.guard?.secure ||
        tools.page==="lock-preview"
    readonly property var files: local
    LocalFileSearch {
        id:local
        setup:finder.setup
        generation:finder.context?.generation ?? 0
        active:!finder.blocked && finder.tools.services?.desktop===true && !!finder.context?.identityValid &&
            ["menu","search"].includes(finder.tools.contentPage)
        query:active ? finder.tools.currentMenu?.query || "" : ""
        onValidated:path=>{
            if (!active || finder.blocked || !finder.context?.identityValid) return
            if (finder.tools.openLocalFile(path)) finder.tools.dismiss()
            else problem="open"
        }
    }
    readonly property var actions: {
        const ids=["record-screen","energy","controls","audio","wifi","bluetooth","tuning","dnd","themeMode","system","weather"]
        const builtins=prefs.builtin.filter(o=>!o.match && !["blank","apps"].includes(o.id))
        const extras=ids.map(k=>host.info(k)).filter(Boolean)
        return builtins.concat(extras.filter(a=>!builtins.some(b=>b.id===a.id)))
    }
    function targets():var {
        if (blocked || !setup.searchWindows || !context?.identityValid ||
                context.workspacePending || context.windowPending) return []
        if (context.canUseJay) return [...new Set((tools.recent || []).concat(tools.windows || []))].filter(w=>w && tools.windows.includes(w))
            .map((window,i)=>({id:"jay-"+i,window,title:window.title,appId:window.appId}))
        if (!context.canFocusWindow) return []
        return context.snapshot.windows.filter(w=>context.windowIds.includes(w.id))
    }

    function applications(query:string):var {
        if (blocked) return []
        if (!query) return prefs.apps
        return Providers.search(query,{apps:prefs.apps,english:I18n.code==="en",
            emoji:false,calculations:false,conversions:false,commands:false,
            fuzzy:setup.searchFuzzy,limit:setup.searchLimit})
    }

    function search(query:string):var {
        if (!query.trim() || blocked) return []
        const windows=targets()
        const generation=context?.generation
        const english=I18n.code==="en"
        const direct=query.trim().startsWith("/")
        const results=direct?[]:Providers.search(query,{
            apps:prefs.apps, actions:actions, windows, favorites:setup.searchFavorite===false?[]:prefs.menu,
            solve:Calculate.solve,english,web:tools.services?.desktop?setup.searchWeb:"off",emoji:setup.searchEmoji,
            calculations:setup.searchCalculate,conversions:setup.searchConvert,commands:setup.searchActions,
            fuzzy:setup.searchFuzzy,limit:setup.searchLimit
        })
        return Files.combine(results,local.rows(query),setup.searchLimit).map(result=>{
            const r=Object.assign({},result)
            if (r.kind==="window") {
                r.target=windows.find(w=>w.id===r.id)
                r.generation=generation
            } else if (r.kind==="copy") {
                if (r.id.startsWith("calc:") && !english) r.text=r.name=r.text.replace(".",",")
                if (r.symbol==="numbers") r.symbol="calculate"
                if (r.symbol==="emoji_emotions") {
                    if (!r.name.includes(r.text)) r.name=r.text+"  "+r.name
                    r.symbol="content_copy"
                }
                r.subtitle=I18n.t("Copiar resultado")+(r.subtitle?"  ·  "+r.subtitle:"")
            }
            r.hint=setup.searchDetails===false?"":r.subtitle || ""
            return r
        })
    }

    function activate(item:var,pointer:bool):void {
        if (!item || !item.id || blocked) return
        if (!item.kind || item.kind==="app" || item.kind==="action") {
            if (item.id==="themeMode") {
                prefs.setOption("settingsTone",prefs.darkFor(prefs.barTheme)?"light":"dark")
                tools.dismiss()
            } else {
                tools.action(item.id,pointer)
                if (item.kind==="action" && item.id==="dnd") tools.dismiss()
            }
            return
        }
        if (item.kind==="file") { local.open(item); return }
        if (item.kind==="copy" && item.text) {
            Quickshell.clipboardText=item.text
            tools.dismiss()
            return
        }
        if (item.kind==="window") {
            const target=item.target
            if (!target || !context.identityValid || context.generation!==item.generation ||
                context.windowPending || context.workspacePending || !setup.searchWindows) return
            if (context.canUseJay && target.window && tools.windows.includes(target.window)) {
                tools.dismiss()
                target.window.activate()
            } else if (!target.window && context.canFocusWindow && context.windowIds.includes(item.id)) {
                tools.dismiss()
                context.focusWindow(item.id,item.generation)
            }
            return
        }
        if (item.kind==="web" && tools.services?.desktop) {
            const url=String(item.text)
            const prefix={duckduckgo:"https://duckduckgo.com/?q=",google:"https://www.google.com/search?q=",
                          brave:"https://search.brave.com/search?q="}[setup.searchWeb]
            if (prefix && url.startsWith(prefix) && Qt.openUrlExternally(url)) tools.dismiss()
        }
    }
}
