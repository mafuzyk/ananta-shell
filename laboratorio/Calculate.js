// Pure Qt 6 QML JS calculator for launcher search queries.
// Imported via `import "Calculate.js" as Calculate` (exposes `solve(text)`).

const _calcEngine = (function () {
    const MAX_INPUT_LENGTH = 512;
    const MAX_TOKENS = 256;
    const MAX_PAREN_DEPTH = 64;
    const MAX_WORK_DIGITS = 34;
    const MAX_OUT_SIG = 15;
    const MAX_ALIGN_SPAN = 42;
    const MAX_EXACT_POW = 64;

    const ZERO = { neg: false, d: "0", e: 0, exact: true };
    const ONE = { neg: false, d: "1", e: 0, exact: true };

    function repeatZero(n) {
        return n > 0 ? "0".repeat(n) : "";
    }

    function addIntStrings(a, b) {
        var i = a.length - 1;
        var j = b.length - 1;
        var carry = 0;
        var out = "";
        while (i >= 0 || j >= 0 || carry > 0) {
            var da = i >= 0 ? a.charCodeAt(i--) - 48 : 0;
            var db = j >= 0 ? b.charCodeAt(j--) - 48 : 0;
            var sum = da + db + carry;
            out = String(sum % 10) + out;
            carry = sum >= 10 ? 1 : 0;
        }
        return out;
    }

    function subIntStrings(big, small) {
        var i = big.length - 1;
        var j = small.length - 1;
        var borrow = 0;
        var out = "";
        while (i >= 0) {
            var da = big.charCodeAt(i--) - 48 - borrow;
            var db = j >= 0 ? small.charCodeAt(j--) - 48 : 0;
            if (da < db) {
                da += 10;
                borrow = 1;
            } else {
                borrow = 0;
            }
            out = String(da - db) + out;
        }
        return out;
    }

    function roundDigits(d, e, maxSig) {
        if (d.length <= maxSig) return { d: d, e: e, truncated: false };
        var roundDigit = d.charCodeAt(maxSig) - 48;
        var kept = d.slice(0, maxSig);
        var newE = e + (d.length - maxSig);
        if (roundDigit >= 5) {
            var bumped = addIntStrings(kept, "1");
            if (bumped.length > kept.length) {
                kept = "1";
                newE += maxSig;
            } else {
                kept = bumped;
            }
        }
        var end = kept.length;
        while (end > 0 && kept.charCodeAt(end - 1) === 48) end--;
        newE += kept.length - end;
        return { d: end === 0 ? "0" : kept.slice(0, end), e: newE, truncated: true };
    }

    function decToNumber(dec) {
        if (dec.d === "0") return 0;
        var topExp = dec.e + dec.d.length - 1;
        var mant = dec.d.charAt(0) + (dec.d.length > 1 ? "." + dec.d.slice(1) : "");
        return Number((dec.neg ? "-" : "") + mant + "e" + topExp);
    }

    function normDec(neg, d, e, exact) {
        var start = 0;
        while (start < d.length && d.charCodeAt(start) === 48) start++;
        if (start === d.length) return ZERO;

        var end = d.length;
        while (end > start && d.charCodeAt(end - 1) === 48) end--;
        e += d.length - end;
        d = d.slice(start, end);

        if (d.length > MAX_WORK_DIGITS) {
            var rounded = roundDigits(d, e, MAX_WORK_DIGITS);
            d = rounded.d;
            e = rounded.e;
            exact = false;
            if (d === "0") return ZERO;
        }

        var topExp = e + d.length - 1;
        if (topExp > 308) return null;
        if (topExp < -308) return ZERO;

        var dec = { neg: !!neg, d: d, e: e, exact: !!exact };
        if (topExp === 308 && !Number.isFinite(decToNumber(dec))) return null;
        return dec;
    }

    function numberToDec(num, exact) {
        if (!Number.isFinite(num)) return null;
        if (num === 0) return ZERO;
        var neg = num < 0;
        var str = String(neg ? -num : num);
        var eIdx = str.indexOf("e");
        if (eIdx < 0) eIdx = str.indexOf("E");
        var mant = eIdx >= 0 ? str.slice(0, eIdx) : str;
        var expShift = eIdx >= 0 ? parseInt(str.slice(eIdx + 1), 10) : 0;
        var dotIdx = mant.indexOf(".");
        var digits = dotIdx >= 0 ? mant.slice(0, dotIdx) + mant.slice(dotIdx + 1) : mant;
        var fracLen = dotIdx >= 0 ? mant.length - 1 - dotIdx : 0;
        return normDec(neg, digits, expShift - fracLen, exact);
    }

    function cmpAbs(a, b) {
        if (a.d === "0" && b.d === "0") return 0;
        if (a.d === "0") return -1;
        if (b.d === "0") return 1;
        var aTop = a.e + a.d.length - 1;
        var bTop = b.e + b.d.length - 1;
        if (aTop !== bTop) return aTop > bTop ? 1 : -1;
        var len = Math.max(a.d.length, b.d.length);
        for (var i = 0; i < len; i++) {
            var ca = i < a.d.length ? a.d.charCodeAt(i) : 48;
            var cb = i < b.d.length ? b.d.charCodeAt(i) : 48;
            if (ca !== cb) return ca > cb ? 1 : -1;
        }
        return 0;
    }

    function addDec(a, b) {
        if (a.d === "0") return b;
        if (b.d === "0") return a;
        var aTop = a.e + a.d.length - 1;
        var bTop = b.e + b.d.length - 1;

        if (a.neg === b.neg) {
            if (aTop - bTop > MAX_ALIGN_SPAN) {
                return { neg: a.neg, d: a.d, e: a.e, exact: false };
            }
            if (bTop - aTop > MAX_ALIGN_SPAN) {
                return { neg: b.neg, d: b.d, e: b.e, exact: false };
            }
            var minE = Math.min(a.e, b.e);
            var sum = addIntStrings(a.d + repeatZero(a.e - minE), b.d + repeatZero(b.e - minE));
            return normDec(a.neg, sum, minE, a.exact && b.exact);
        }

        var cmp = cmpAbs(a, b);
        if (cmp === 0) return ZERO;
        var big = cmp > 0 ? a : b;
        var small = cmp > 0 ? b : a;
        var bigTop = big.e + big.d.length - 1;
        var smallTop = small.e + small.d.length - 1;
        if (bigTop - smallTop > MAX_ALIGN_SPAN) {
            return { neg: big.neg, d: big.d, e: big.e, exact: false };
        }
        var diffMinE = Math.min(big.e, small.e);
        var diff = subIntStrings(
            big.d + repeatZero(big.e - diffMinE),
            small.d + repeatZero(small.e - diffMinE)
        );
        return normDec(big.neg, diff, diffMinE, a.exact && b.exact);
    }

    function subDec(a, b) {
        if (b.d === "0") return a;
        return addDec(a, { neg: !b.neg, d: b.d, e: b.e, exact: b.exact });
    }

    function mulDec(a, b) {
        if (a.d === "0" || b.d === "0") return ZERO;
        var m = a.d.length;
        var n = b.d.length;
        var prod = new Array(m + n);
        for (var k = 0; k < prod.length; k++) prod[k] = 0;

        for (var i = m - 1; i >= 0; i--) {
            var ai = a.d.charCodeAt(i) - 48;
            var carry = 0;
            for (var j = n - 1; j >= 0; j--) {
                var sum = prod[i + j + 1] + ai * (b.d.charCodeAt(j) - 48) + carry;
                prod[i + j + 1] = sum % 10;
                carry = (sum - prod[i + j + 1]) / 10;
            }
            prod[i] += carry;
        }

        var digits = "";
        for (var p = 0; p < prod.length; p++) digits += String(prod[p]);
        return normDec(a.neg !== b.neg, digits, a.e + b.e, a.exact && b.exact);
    }

    function cmpDigitArrays(a, b) {
        if (a.length !== b.length) return a.length > b.length ? 1 : -1;
        for (var i = 0; i < a.length; i++) {
            if (a[i] !== b[i]) return a[i] > b[i] ? 1 : -1;
        }
        return 0;
    }

    function subDigitArrays(big, small) {
        var out = big.slice();
        var i = out.length - 1;
        var j = small.length - 1;
        var borrow = 0;
        while (i >= 0) {
            var val = out[i] - borrow - (j >= 0 ? small[j--] : 0);
            if (val < 0) {
                val += 10;
                borrow = 1;
            } else {
                borrow = 0;
            }
            out[i--] = val;
        }
        var lead = 0;
        while (lead < out.length && out[lead] === 0) lead++;
        return out.slice(lead);
    }

    function divDec(a, b) {
        if (b.d === "0") return null;
        if (a.d === "0") return ZERO;

        var divisor = new Array(b.d.length);
        for (var di = 0; di < b.d.length; di++) divisor[di] = b.d.charCodeAt(di) - 48;

        var m = a.d.length;
        var rem = [];
        var qDigits = "";
        var lastK = 0;
        var k = 0;
        var maxSteps = m + MAX_WORK_DIGITS + 38;

        while (k < maxSteps) {
            var digit = k < m ? a.d.charCodeAt(k) - 48 : 0;
            if (rem.length > 0 || digit !== 0) rem.push(digit);

            var q = 0;
            while (cmpDigitArrays(rem, divisor) >= 0) {
                rem = subDigitArrays(rem, divisor);
                q++;
            }

            if (q > 0 || qDigits.length > 0) {
                qDigits += String(q);
                lastK = k;
            }

            if (k >= m - 1 && rem.length === 0) break;
            if (qDigits.length >= MAX_WORK_DIGITS + 2) break;
            k++;
        }

        var terminated = k >= m - 1 && rem.length === 0;
        var exp = m - 1 - lastK + (a.e - b.e);
        return normDec(a.neg !== b.neg, qDigits, exp, a.exact && b.exact && terminated);
    }

    function powDec(base, exp) {
        if (exp.d === "0") return ONE;

        if (exp.e >= 0) {
            var expNum = decToNumber(exp);
            if (Number.isSafeInteger(expNum) && Math.abs(expNum) <= MAX_EXACT_POW) {
                if (base.d === "0") return expNum < 0 ? null : ZERO;
                var n = Math.abs(expNum);
                var res = ONE;
                var cur = base;
                while (n > 0) {
                    if (n % 2 === 1) {
                        res = mulDec(res, cur);
                        if (res === null) return null;
                    }
                    n = Math.floor(n / 2);
                    if (n > 0) {
                        cur = mulDec(cur, cur);
                        if (cur === null) return null;
                    }
                }
                return expNum < 0 ? divDec(ONE, res) : res;
            }
        }

        var bVal = decToNumber(base);
        var eVal = decToNumber(exp);
        var powVal = Math.pow(bVal, eVal);
        return numberToDec(powVal, false);
    }

    function pctDec(a) {
        if (a.d === "0") return ZERO;
        return normDec(a.neg, a.d, a.e - 2, a.exact);
    }

    function formatDecimal(dec) {
        if (dec === null) return "";
        if (dec.d === "0") return "0";

        if (!dec.exact && dec.d.length > MAX_OUT_SIG) {
            var rounded = roundDigits(dec.d, dec.e, MAX_OUT_SIG);
            if (rounded.d === "0") return "0";
            dec = normDec(dec.neg, rounded.d, rounded.e, false);
            if (dec === null) return "";
            if (dec.d === "0") return "0";
        }

        var sign = dec.neg ? "-" : "";
        var d = dec.d;
        var e = dec.e;
        var topExp = e + d.length - 1;

        if (topExp > 20 || topExp < -12) {
            return (
                sign +
                d.charAt(0) +
                (d.length > 1 ? "." + d.slice(1) : "") +
                "e" +
                (topExp >= 0 ? "+" : "") +
                topExp
            );
        }

        if (e >= 0) return sign + d + repeatZero(e);

        if (topExp >= 0) {
            var split = topExp + 1;
            return sign + d.slice(0, split) + "." + d.slice(split);
        }

        return sign + "0." + repeatZero(-topExp - 1) + d;
    }

    function tokenize(s) {
        var tokens = [];
        var i = 0;
        var n = s.length;

        while (i < n) {
            var ch = s.charAt(i);
            if (/\s/.test(ch)) {
                i++;
                continue;
            }

            if ((ch >= "0" && ch <= "9") || ch === "." || ch === ",") {
                var intDigits = "";
                var fracDigits = "";
                while (i < n) {
                    var c = s.charAt(i);
                    if (c >= "0" && c <= "9") {
                        intDigits += c;
                        i++;
                    } else {
                        break;
                    }
                }
                if (i < n && (s.charAt(i) === "." || s.charAt(i) === ",")) {
                    i++;
                    while (i < n) {
                        var fc = s.charAt(i);
                        if (fc >= "0" && fc <= "9") {
                            fracDigits += fc;
                            i++;
                        } else {
                            break;
                        }
                    }
                    if (fracDigits.length === 0) return null;
                }
                if (i < n && (s.charAt(i) === "." || s.charAt(i) === ",")) return null;
                if (intDigits.length === 0 && fracDigits.length === 0) return null;

                var num = normDec(false, intDigits + fracDigits, -fracDigits.length, true);
                if (num === null) return null;
                tokens.push({ type: "num", val: num });
            } else if (ch === "(") {
                tokens.push({ type: "lparen" });
                i++;
            } else if (ch === ")") {
                tokens.push({ type: "rparen" });
                i++;
            } else if (ch === "%") {
                tokens.push({ type: "pct" });
                i++;
            } else if (ch === "+") {
                tokens.push({ type: "op", op: "+" });
                i++;
            } else if (ch === "-" || ch === "\u2212") {
                tokens.push({ type: "op", op: "-" });
                i++;
            } else if (ch === "*" || ch === "\u00d7") {
                tokens.push({ type: "op", op: "*" });
                i++;
            } else if (ch === "/" || ch === "\u00f7") {
                tokens.push({ type: "op", op: "/" });
                i++;
            } else if (ch === "^") {
                tokens.push({ type: "op", op: "^" });
                i++;
            } else {
                return null;
            }

            if (tokens.length > MAX_TOKENS) return null;
        }

        return tokens;
    }

    function precedence(op) {
        if (op === "+" || op === "-") return 1;
        if (op === "*" || op === "/") return 2;
        if (op === "u+" || op === "u-") return 3;
        if (op === "^") return 4;
        return 0;
    }

    function evaluateTokens(tokens, hasEquals) {
        var values = [];
        var ops = [];
        var expectOperand = true;
        var justUnary = false;
        var justPct = false;
        var parenDepth = 0;
        var hasOperation = false;

        function applyTop() {
            var op = ops.pop();
            if (op === "u+") return values.length >= 1;
            if (op === "u-") {
                if (values.length < 1) return false;
                var v = values.pop();
                values.push(v.d === "0" ? ZERO : { neg: !v.neg, d: v.d, e: v.e, exact: v.exact });
                return true;
            }
            if (values.length < 2) return false;
            var b = values.pop();
            var a = values.pop();
            var res = null;
            if (op === "+") res = addDec(a, b);
            else if (op === "-") res = subDec(a, b);
            else if (op === "*") res = mulDec(a, b);
            else if (op === "/") res = divDec(a, b);
            else if (op === "^") res = powDec(a, b);
            if (res === null) return false;
            values.push(res);
            return true;
        }

        for (var i = 0; i < tokens.length; i++) {
            var tok = tokens[i];
            if (tok.type === "num") {
                if (!expectOperand) return "";
                values.push(tok.val);
                expectOperand = false;
                justUnary = false;
                justPct = false;
            } else if (tok.type === "lparen") {
                if (!expectOperand) return "";
                parenDepth++;
                if (parenDepth > MAX_PAREN_DEPTH) return "";
                ops.push("(");
                expectOperand = true;
                justUnary = false;
                justPct = false;
            } else if (tok.type === "rparen") {
                if (expectOperand || parenDepth === 0) return "";
                while (ops.length > 0 && ops[ops.length - 1] !== "(") {
                    if (!applyTop()) return "";
                }
                if (ops.length === 0) return "";
                ops.pop();
                parenDepth--;
                expectOperand = false;
                justUnary = false;
                justPct = false;
            } else if (tok.type === "pct") {
                if (expectOperand || justPct || values.length < 1) return "";
                var pv = pctDec(values.pop());
                if (pv === null) return "";
                values.push(pv);
                hasOperation = true;
                justPct = true;
                expectOperand = false;
            } else if (tok.type === "op") {
                if (expectOperand) {
                    if ((tok.op !== "+" && tok.op !== "-") || justUnary) return "";
                    ops.push(tok.op === "-" ? "u-" : "u+");
                    expectOperand = true;
                    justUnary = true;
                    justPct = false;
                } else {
                    hasOperation = true;
                    var p = precedence(tok.op);
                    var rightAssoc = tok.op === "^";
                    while (ops.length > 0) {
                        var top = ops[ops.length - 1];
                        if (top === "(") break;
                        var tp = precedence(top);
                        if (tp > p || (tp === p && !rightAssoc)) {
                            if (!applyTop()) return "";
                        } else {
                            break;
                        }
                    }
                    ops.push(tok.op);
                    expectOperand = true;
                    justUnary = false;
                    justPct = false;
                }
            }
        }

        if (expectOperand || parenDepth !== 0) return "";
        while (ops.length > 0) {
            if (ops[ops.length - 1] === "(") return "";
            if (!applyTop()) return "";
        }
        if (values.length !== 1) return "";
        if (!hasEquals && !hasOperation) return "";
        return formatDecimal(values[0]);
    }

    return function solve(text) {
        if (typeof text !== "string" || text.length > MAX_INPUT_LENGTH) return "";
        var trimmed = text.trim();
        if (!trimmed) return "";

        var hasEquals = false;
        if (trimmed.charAt(0) === "=") {
            hasEquals = true;
            trimmed = trimmed.slice(1).trim();
            if (!trimmed) return "";
        }

        var tokens = tokenize(trimmed);
        if (!tokens || tokens.length === 0) return "";
        return evaluateTokens(tokens, hasEquals);
    };
})();

function solve(text) {
    return _calcEngine(text);
}
