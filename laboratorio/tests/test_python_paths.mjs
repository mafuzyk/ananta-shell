// node --test laboratorio/tests/test_python_paths.mjs — no dependencies.
import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync, readdirSync} from "node:fs"

const root = new URL("../", import.meta.url)
const files = readdirSync(root).filter(name => name.endsWith(".qml")).sort()

test("QML helpers resolve the Python executable through ANANTA_PYTHON",()=>{
    assert.ok(files.length > 0,"no QML files found in laboratorio/")
    const violations = []
    for (const file of files) {
        const lines = readFileSync(new URL(file,root),"utf8").split(/\r?\n/)
        lines.forEach((line,index)=>{
            if (/["']python3["']/.test(line) && !line.includes("ANANTA_PYTHON"))
                violations.push(file+":"+(index+1)+": "+line.trim())
        })
    }
    assert.deepEqual(violations,[],"hardcoded python3 executable without ANANTA_PYTHON:\n"+violations.join("\n"))
})
