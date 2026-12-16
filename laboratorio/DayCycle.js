// A minute of wall time, never a UTC duration. This keeps daily schedules
// stable across DST and timezone changes.
function time(m) {
    return ("0"+Math.floor(m/60)).slice(-2)+":"+("0"+(m%60)).slice(-2)
}
function minutes(s) {
    const match=typeof s==="string" && /^([01]?\d|2[0-3]):([0-5]\d)$/.exec(s.trim())
    return match ? Number(match[1])*60+Number(match[2]) : -1
}
function elapsed(m,start) {
    return (m-start+1440)%1440
}
function solarTime(s,day) {
    return typeof s==="string" && s.slice(0,11)===day+"T" ? minutes(s.slice(11)) : -1
}
function bounds(start,end,day,forecast) {
    const i=forecast && Array.isArray(forecast.time)?forecast.time.indexOf(day):-1
    if (i>=0 && forecast.sunrise && forecast.sunset) {
        const dawn=solarTime(forecast.sunrise[i],day)
        const dusk=solarTime(forecast.sunset[i],day)
        if (dawn>=0 && dusk>dawn) return {start:dusk,end:dawn,solar:true}
    }
    return {start:start,end:end,solar:false}
}
function sample(cfg,m,day,forecast) {
    const b=bounds(cfg.nightStart,cfg.nightEnd,day,cfg.nightMode==="sun"?forecast:null)
    const len=elapsed(b.end,b.start)
    const always=cfg.nightMode==="always"
    const enabled=always || ((cfg.nightMode==="sun" || cfg.nightMode==="schedule") && len>0)
    const night=always || (enabled && elapsed(m,b.start)<len)
    const ramp=Math.min(cfg.nightFade,len,1440-len)
    const distance=elapsed(m,night?b.start:b.end)
    const progress=always || !ramp ? 1 : Math.min(1,distance/ramp)
    const ease=progress*progress*(3-2*progress)
    const amount=!enabled?0:night?ease:1-ease
    return {enabled:enabled,night:night,solar:b.solar,amount:amount,
        phase:cfg.nightMode+":"+(night?"night":"day"),
        temperature:Math.round(cfg.dayTemp+(cfg.nightTemp-cfg.dayTemp)*amount),
        dim:Math.round(100+(cfg.nightDim-100)*amount)}
}
function thermal(degrees,unit,shortForm) {
    if (!Number.isFinite(degrees)) return "—"
    const fahrenheit=unit==="f"
    return Math.round(fahrenheit ? degrees*1.8+32 : degrees)+"°"+(shortForm?"":fahrenheit?"F":"C")
}
function windSpeed(kmh,unit) {
    if (!Number.isFinite(kmh) || kmh<0) return "—"
    if (unit==="ms") return Math.round(kmh/3.6*10)/10+" m/s"
    if (unit==="mph") return Math.round(kmh/1.609344)+" mph"
    return Math.round(kmh)+" km/h"
}
function validForecast(data) {
    if (!data || !data.current || !data.daily) return false
    const c=data.current, d=data.daily
    if (![c.temperature_2m,c.weather_code,c.relative_humidity_2m,c.wind_speed_10m,c.is_day].every(Number.isFinite)) return false
    return Array.isArray(d.time) && d.time.length>0 && d.time.length<=16 &&
        d.time.every(s=>typeof s==="string" && /^\d{4}-\d\d-\d\d$/.test(s)) &&
        [d.weather_code,d.temperature_2m_max,d.temperature_2m_min]
            .every(values=>Array.isArray(values) && values.length===d.time.length && values.every(Number.isFinite)) &&
        Array.isArray(d.precipitation_probability_max) &&
        d.precipitation_probability_max.length===d.time.length &&
        d.precipitation_probability_max.every(v=>v===null || v===undefined || Number.isFinite(v))
}
