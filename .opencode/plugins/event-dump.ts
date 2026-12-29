
import { appendFile, writeFile } from "node:fs/promises"
import { Plugin } from "@opencode/plugin"

const output = "/tmp/opencode-events.jsonl"

export default Plugin.define({
  id: "event-dump",

  async setup(ctx) {
    await writeFile(output, "")

    console.log("Event logger started:", output)

    const controller = new AbortController()

    void (async () => {
      try {
        for await (const event of ctx.event.subscribe({
          signal: controller.signal,
        })) {
          await appendFile(
            output,
            JSON.stringify(event) + "\n"
          )
        }
      } catch (error) {
        if (!controller.signal.aborted) {
          console.error("Event logger error:", error)
        }
      }
    })()

    return () => controller.abort()
  },
})
