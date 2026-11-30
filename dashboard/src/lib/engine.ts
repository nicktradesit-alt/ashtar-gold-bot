import { spawn } from "node:child_process"
import path from "node:path"

const root = path.resolve(process.cwd(), "..")
const python = path.join(root, ".venv", "bin", "python")

export async function runEngine(command: "simulate" | "paper-session", payload: unknown): Promise<unknown> {
  return await new Promise((resolve, reject) => {
    const child = spawn(python, ["-m", "ashtar_bot.cli", command, "--stdin-json"], {
      cwd: root,
      env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1" },
    })
    let out = ""
    let err = ""
    child.stdout.on("data", (chunk: Buffer) => {
      out += chunk.toString()
    })
    child.stderr.on("data", (chunk: Buffer) => {
      err += chunk.toString()
    })
    child.on("error", (error) => {
      reject(error)
    })
    child.on("close", (code) => {
      if (code !== 0) {
        reject(new Error(err.trim() || out.trim() || `engine exited ${code}`))
        return
      }
      try {
        resolve(JSON.parse(out) as unknown)
      } catch {
        reject(new Error("engine returned unreadable JSON"))
      }
    })
    child.stdin.write(JSON.stringify(payload))
    child.stdin.end()
  })
}
