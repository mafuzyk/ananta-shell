pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import Quickshell.Io
import "DayCycle.js" as Cycle

// No GPS or IP lookup. Periodic access needs an explicit local opt-in.
Scope {
    id: weather
    required property var prefs
    readonly property string place: prefs.city.name
    readonly property var data: prefs.forecast
    readonly property bool available: data?.city === place && Cycle.validForecast(data) &&
        (!data.location || data.location===location)
    readonly property string location: [place,prefs.city.lat,prefs.city.lon].join("|")
    property string requestedCity: ""
    property double lastTry: 0
    property bool background: false
    property bool cancelled: false
    property var pending: null
    readonly property bool automatic: prefs.ready && !!prefs.setup.weatherAuto && !!prefs.host.desktopMode &&
        !!prefs.host.tools?.services?.canChange && !Quickshell.env("MAFU_NESTED")
    function degrees(c:var,brief:bool):string {return Cycle.thermal(c,prefs.setup.weatherUnit,brief)}
    readonly property string wind: available ? Cycle.windSpeed(data.current.wind_speed_10m,prefs.setup.weatherWind) : "—"
    function check():void {
        if (!automatic || busy || !place) return
        const age=available && Number.isFinite(data.received)?Date.now()-data.received:Infinity
        if ((age<0 || age>=prefs.setup.weatherInterval*60000) && Date.now()-lastTry>=5*60000) refresh(true)
    }
    onAutomaticChanged: {
        if (automatic) {lastTry=0;Qt.callLater(check)}
        else if (background && busy && !pending) {cancelled=true;request.running=false}
    }
    Timer {
        running:weather.automatic
        interval:60000; repeat:true
        onTriggered:weather.check()
    }
    readonly property bool busy: request.running
    readonly property string temperature: available ? degrees(data.current.temperature_2m,false) : I18n.t("Clima")
    readonly property string description: available ? describe(data.current.weather_code) : I18n.t("Ver previsão")
    readonly property string glyph: available ? symbol(data.current.weather_code,!!data.current.is_day) : "partly_cloudy_day"
    property string error: ""
    property bool finding: false
    property bool started: false
    property var result: []
    function symbol(code: int, day: bool): string {
        if (code <= 1) return day ? "sunny":"nightlight"
        if (code === 2) return "partly_cloudy_day"
        if (code < 50) return "cloud"
        if (code >= 95) return "bolt"
        return "water_drop"
    }
    function describe(code: int): string {
        if (code === 0) return I18n.t("Céu limpo")
        if (code <= 2) return I18n.t("Poucas nuvens")
        if (code === 3) return I18n.t("Nublado")
        if (code < 50) return I18n.t("Neblina")
        if (code < 60) return I18n.t("Garoa")
        if (code < 70) return I18n.t("Chuva")
        if (code < 80) return I18n.t("Neve")
        if (code < 95) return I18n.t("Pancadas")
        return I18n.t("Trovoadas")
    }
    function launch(url: string, lookup: bool, autoRefresh: bool): void {
        background=autoRefresh
        cancelled=false
        pending=null
        requestedCity=location
        if (!lookup) lastTry=Date.now()
        finding = lookup
        error = ""
        started = false
        request.command = [Quickshell.env("ANANTA_CURL") || "curl","-q","--silent","--fail","--max-time","9","--max-filesize","131072","--proto","=https",url]
        request.running = true
    }
    function resumePending(): void {
        if (!pending || busy) return
        const next=pending
        pending=null
        launch(next.url,next.lookup,next.autoRefresh)
    }
    function run(url: string, lookup: bool, autoRefresh: bool): bool {
        if (Quickshell.env("MAFU_NESTED") || prefs.host.guard?.locked || prefs.host.guard?.secure) return false
        if (busy) {
            // A background refresh must never swallow a user's search or pick.
            if (!background) return false
            pending={url:url,lookup:lookup,autoRefresh:autoRefresh}
            cancelled=true
            request.running=false
            return true
        }
        launch(url,lookup,autoRefresh)
        return true
    }
    function search(text: string): void {
        result = []
        const clean = text.trim()
        if (clean.length < 2) { error = "Informe uma cidade."; return }
        const language = I18n.code === "en" ? "en" : "pt"
        run("https://geocoding-api.open-meteo.com/v1/search?language="+language+
            "&count=4&name="+encodeURIComponent(Array.from(clean).slice(0,100).join("")),true,false)
    }
    function pick(city: var): bool {
        if (!city || typeof city.name!=="string" || !city.name.trim() ||
                !Number.isFinite(city.latitude) || !Number.isFinite(city.longitude) ||
                Math.abs(city.latitude)>90 || Math.abs(city.longitude)>180) return false
        if (busy && !background) return false
        prefs.city = {name:city.name.trim(),lat:city.latitude,lon:city.longitude}
        result = []
        prefs.save()
        refresh()
        return true
    }
    function refresh(autoRefresh=false):bool {
        if (!Number.isFinite(prefs.city.lat) || !Number.isFinite(prefs.city.lon) ||
                Math.abs(prefs.city.lat)>90 || Math.abs(prefs.city.lon)>180) return false
        return run("https://api.open-meteo.com/v1/forecast?latitude="+Number(prefs.city.lat).toFixed(4)+
            "&longitude="+Number(prefs.city.lon).toFixed(4)+
            "&current=temperature_2m,weather_code,relative_humidity_2m,is_day,wind_speed_10m"+
            "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset&forecast_days=5&timezone=auto",false,autoRefresh)
    }
    Process {
        id: request
        stdout: StdioCollector { id: output; waitForEnd: true }
        onStarted: weather.started = true
        onRunningChanged: {
            if (request.running) return
            if (weather.pending) { Qt.callLater(weather.resumePending); return }
            if (weather.started || weather.cancelled ||
                    weather.requestedCity!==weather.location || (weather.background && !weather.automatic)) return
            weather.finding = false
            weather.background = false
            weather.error = "Não foi possível executar o curl. Instale-o ou defina ANANTA_CURL."
        }
        onExited: (code,signal) => {
            if (weather.cancelled || weather.requestedCity!==weather.location || (weather.background && !weather.automatic)) return
            if (code || signal) { weather.error = "Sem conexão com o Open-Meteo."; return }
            try {
                const response = JSON.parse(output.text)
                if (weather.finding) {
                    weather.result = (Array.isArray(response.results)?response.results:[]).filter(c =>
                        c && typeof c.name==="string" && c.name.length<=150 &&
                        Number.isFinite(c.latitude) && Number.isFinite(c.longitude)).slice(0,4)
                    if (!weather.result.length) weather.error = "Não encontrei a cidade."
                } else {
                    if (!Cycle.validForecast(response))
                        throw Error("resposta incompleta")
                    const daily = Object.assign({},response.daily,{
                        precipitation_probability_max:response.daily.precipitation_probability_max.map(v=>Number.isFinite(v)?v:0)
                    })
                    weather.prefs.forecast = {city:weather.place,location:weather.location,current:response.current,daily:daily,received:Date.now()}
                    weather.prefs.save()
                }
            } catch(e) { weather.error = "Previsão indisponível agora." }
        }
    }
}
