import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import vm from "node:vm"
const api=vm.createContext({})
vm.runInContext(readFileSync(new URL("../DayCycle.js",import.meta.url),"utf8"),api)
const config={nightMode:"schedule",nightStart:1110,nightEnd:420,nightFade:30,dayTemp:6500,nightTemp:3900,nightDim:80}
const day="2026-12-15"
const solar={time:[day],sunrise:[day+"T05:10"],sunset:[day+"T17:30"]}
const at=(minute,options={},sun=solar)=>api.sample({...config,...options},minute,day,sun)
test("clock editor parses complete times without overflow",()=>{
  for(let m=0;m<1440;m++)assert.equal(api.minutes(api.time(m)),m)
  for(const s of ["23:60","12:3","-1:00",":00","24:00","5:09 pm","12:90","",null])assert.equal(api.minutes(s),-1)
  assert.equal(api.minutes(" 5:01 "),301)
})
test("overnight interval follows local day, starts soft at each edge",()=>{
  assert.equal(at(10).amount,1)
  assert.equal(at(419).dim,80)
  assert.equal(at(420).amount,1)
  assert.equal(at(435).amount,0.5)
  assert.equal(at(450).amount,0)
  assert.equal(at(1109).temperature,6500)
  assert.equal(at(1110).amount,0)
  assert.equal(at(1125).temperature,5200)
  assert.equal(at(1125).dim,90)
  assert.equal(at(1140).amount,1)
  assert.equal(at(430).night,false)
  assert.equal(at(1111).night,true)
  assert.equal(at(420,{nightFade:0}).temperature,6500)
})
test("disabled, full day, equal endpoints, short intervals and manual override",()=>{
  assert.equal(at(1250,{nightMode:"off"}).enabled,false)
  assert.equal(at(900,{nightMode:"always"}).temperature,3900)
  assert.equal(at(300,{nightStart:420}).enabled,false)
  for(let minute=0;minute<1440;minute++){
    const x=at(minute,{nightStart:30,nightEnd:32,nightFade:90})
    assert(x.amount>=0 && x.amount<=1)
    assert.equal(x.night,minute>=30&&minute<32)
  }
  assert.equal(at(31,{nightStart:30,nightEnd:32,nightFade:90}).amount,0.5)
  assert.notEqual(at(500).phase,at(1400).phase)
  assert.equal(at(1400).phase,at(50).phase)
})
test("sun uses local forecast for today only, otherwise scheduled hours",()=>{
  assert.equal(at(1080,{nightMode:"sun"}).temperature,3900)
  for(const sun of [null,{}, {...solar,sunrise:[null]}, {...solar,time:["2026-12-14"]},{...solar,sunset:["2026-12-14T17:31"]},{...solar,sunrise:[day+"T29:00"]}]){
    assert.equal(at(1080,{nightMode:"sun"},sun).temperature,6500)
  }
  assert.equal(at(345,{nightMode:"sun"}).temperature,6500)
})
test("weather units and response checks handle zero and missing values",()=>{
  assert.equal(api.thermal(0,"f"),"32°F")
  assert.equal(api.thermal(-40,"c",true),"-40°")
  assert.equal(api.thermal(null,"f"),"—")
  assert.equal(api.windSpeed(36,"ms"),"10 m/s")
  assert.equal(api.windSpeed(16.09344,"mph"),"10 mph")
  assert.equal(api.windSpeed(0,"kmh"),"0 km/h")
  assert.equal(api.windSpeed(-1,"kmh"),"—")
  const daily={...solar,weather_code:[2],temperature_2m_max:[35],temperature_2m_min:[24],precipitation_probability_max:[0]}
  const current={temperature_2m:30,is_day:1,weather_code:1,wind_speed_10m:10,relative_humidity_2m:85}
  assert.equal(api.validForecast({current,daily}),true)
  assert.equal(api.validForecast({current,daily:{...daily,precipitation_probability_max:[null]}}),true)
  assert.equal(api.validForecast({current,daily:{...daily,precipitation_probability_max:[undefined]}}),true)
  for(const data of [
    {},null,{current,daily:{}},
    {current,daily:{...daily,temperature_2m_max:["a"]}},
    {current,daily:{...daily,temperature_2m_max:[null]}},
    {current,daily:{...daily,temperature_2m_max:[Infinity]}},
    {current,daily:{...daily,temperature_2m_min:[NaN]}},
    {current,daily:{...daily,weather_code:[null]}},
    {current,daily:{...daily,precipitation_probability_max:["a"]}},
    {current,daily:{...daily,precipitation_probability_max:[null,0]}},
    {current:{...current,temperature_2m:null},daily}
  ])assert.equal(api.validForecast(data),false)
})
