// Run with node --test tests/test_calculate.mjs. No display or external dependencies.
import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const source = readFileSync(new URL("../Calculate.js", import.meta.url), "utf8")
const calc = {}
runInNewContext(source, calc, {filename: "Calculate.js"})

test("Qt 6 pure JS compatibility and forbidden primitives guard", () => {
    assert.equal(typeof calc.solve, "function")
    assert.equal(/^\s*\.pragma\b/m.test(source), false)
    assert.equal(/^\s*(?:export|import)\b/m.test(source), false)
    assert.equal(/\beval\s*\(/.test(source), false)
    assert.equal(/\bFunction\b/.test(source), false)
})

test("Basic operations, Unicode operators, whitespace and precedence", () => {
    assert.equal(calc.solve("2 + 3 * 4"), "14")
    assert.equal(calc.solve("(2 + 3) * 4"), "20")
    assert.equal(calc.solve(" 10 − 3 × 2 ÷ 4 "), "8.5")
    assert.equal(calc.solve("2 ^ 3 ^ 2"), "512")
    assert.equal(calc.solve("2^3 + 4*5 - 6/2"), "25")
    assert.equal(calc.solve("((1 + 2) * (3 + 4)) / 7"), "3")
    assert.equal(calc.solve("0 ^ 0"), "1")
})

test("Unary signs and interaction with exponentiation and subtraction", () => {
    assert.equal(calc.solve("-2 ^ 2"), "-4")
    assert.equal(calc.solve("(-2) ^ 2"), "4")
    assert.equal(calc.solve("2 ^ -2"), "0.25")
    assert.equal(calc.solve("2 ^ -2 ^ 2"), "0.0625")
    assert.equal(calc.solve("5 - -2"), "7")
    assert.equal(calc.solve("5 + -2"), "3")
    assert.equal(calc.solve("5 * -2"), "-10")
    assert.equal(calc.solve("-(2 + 3) * 4"), "-20")
    assert.equal(calc.solve("+(2 + 3) * 2"), "10")
    assert.equal(calc.solve("−(1 + 2) × −3"), "9")
})

test("Optional '=' prefix and bare literal rejection", () => {
    for (const bare of ["42", "0", "3.14", "3,14", "-5", "−5", "+5", "(42)", "-(42)", "  12.3  "]) {
        assert.equal(calc.solve(bare), "", `Expected empty for bare literal: ${bare}`)
    }
    assert.equal(calc.solve("=42"), "42")
    assert.equal(calc.solve("= 0042.500 "), "42.5")
    assert.equal(calc.solve("=3,14"), "3.14")
    assert.equal(calc.solve("=.5"), "0.5")
    assert.equal(calc.solve("=,5"), "0.5")
    assert.equal(calc.solve("=-5"), "-5")
    assert.equal(calc.solve("=−5"), "-5")
    assert.equal(calc.solve("=+5"), "5")
    assert.equal(calc.solve("=-0"), "0")
    assert.equal(calc.solve("=(42)"), "42")
    assert.equal(calc.solve("= 2 + 3 * 4"), "14")
})

test("Comma and dot decimals, canonical formatting and decimal precision", () => {
    assert.equal(calc.solve("0.1 + 0.2"), "0.3")
    assert.equal(calc.solve("0,1 + 0,2"), "0.3")
    assert.equal(calc.solve("0.1 + 0.2 - 0.3"), "0")
    assert.equal(calc.solve("0.14 * 100"), "14")
    assert.equal(calc.solve("100 - 99.9"), "0.1")
    assert.equal(calc.solve("0.3 / 0.1"), "3")
    assert.equal(calc.solve("1,5 × 2,4"), "3.6")
    assert.equal(calc.solve("2.5 + 2.5"), "5")
    assert.equal(calc.solve(".5 + ,25"), "0.75")
    assert.equal(calc.solve("0.0000001 + 0.0000002"), "0.0000003")
    assert.equal(calc.solve("(1 / 3) * 3"), "1")
    assert.equal(calc.solve("1 / 8"), "0.125")
    assert.equal(calc.solve("1000 ^ (1 / 3)"), "10")
})

test("Postfix percentage in clear contexts and rejection of ambiguous/binary uses", () => {
    assert.equal(calc.solve("50%"), "0.5")
    assert.equal(calc.solve("=50%"), "0.5")
    assert.equal(calc.solve("=-50%"), "-0.5")
    assert.equal(calc.solve("200 * 15%"), "30")
    assert.equal(calc.solve("15% * 200"), "30")
    assert.equal(calc.solve("200 / 50%"), "400")
    assert.equal(calc.solve("(10 + 40)%"), "0.5")
    assert.equal(calc.solve("100 ^ 50%"), "10")
    assert.equal(calc.solve("50% ^ 2"), "0.25")
    assert.equal(calc.solve("100 + 20%"), "100.2")

    for (const badPct of ["%", "=%", "2 + %", "10 % 3", "50%%", "50% %", "50% 2", "50%(2)"]) {
        assert.equal(calc.solve(badPct), "", `Expected empty for invalid pct: ${badPct}`)
    }
})

test("Invalid, incomplete, non-finite and non-expression inputs return empty string", () => {
    for (const invalid of [
        undefined, null, 123, {}, [],
        "", "   ", "=", "=   ",
        "firefox", "=firefox", "7zip", "2 + a", "1e5", "=1e5", "Math.sin(1)",
        "2 +", "=2 +", "(2 + 3", "2 + 3)", "()", "=()", "=+", "=-",
        "=5.", "=5,", "5. + 1", "5, + 1", "1 + .", "1 + ,",
        "1.2.3 + 1", "1,2.3 + 1", "2 3", "2(3)", "(2)(3)", "(2)3",
        "2**3", "2//3", "--5", "+-5", "++5", "1 = 2", "==2",
        "1 / 0", "-1 / 0", "0 / 0", "1 / (2 - 2)", "0 ^ -1",
        "(-2) ^ 0.5", "(-1) ^ (1 / 2)", "10 ^ 1000", "2 ^ 1024"
    ]) {
        assert.equal(calc.solve(invalid), "", `Expected empty for: ${String(invalid)}`)
    }
})

test("Bounds against excessive nesting and oversized input", () => {
    const deepValid = "(".repeat(30) + "1 + 2" + ")".repeat(30)
    assert.equal(calc.solve(deepValid), "3")

    const tooDeep = "(".repeat(100) + "1 + 2" + ")".repeat(100)
    assert.equal(calc.solve(tooDeep), "")

    const tooLong = "1+".repeat(400) + "1"
    assert.equal(calc.solve(tooLong), "")
})
