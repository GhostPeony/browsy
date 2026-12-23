# Browsy
![browsy](https://github.com/user-attachments/assets/7b3984d9-14a0-4457-9949-427a2aff7686)

Browsy helps an AI agent fill out web forms. It works in the browser the agent already has open.

It gives the agent two tools:

- `read_form` lists every box on the page with a number, its label, its choices and what's in it now.
- `fill_form` fills all of them in one step, then reports what each box really holds so the agent can catch its own mistakes.

Browsy has no AI of its own. It fills and checks the boxes, and your agent submits the form when the answers are right.

This is an early version, rebuilt to work with [NVIDIA NOCA](https://github.com/NVIDIA/NOCA). You can read how we tested it in [Agents Still Have to Learn the Old Internet](https://openfrontiers.xyz/articles/agents-still-have-to-learn-the-old-internet/).

## Results

We gave NOCA the same 21 web forms with three models, once with its own browser tools and once with Browsy. All three were faster and used fewer tokens with Browsy.

| Model | Accuracy | Average time per form | Average tokens per form | Average cost per form |
|---|---:|---:|---:|---:|
| Qwen4 35B | 16 of 21 correct | 91 seconds | 128K | Local compute |
| **Qwen4 35B + Browsy** | **16 of 21 correct** | **48 seconds** | **50K** | **Local compute** |
| Claude Haiku 5.5 | 15 of 21 correct | 204 seconds | 2.1M | 23¢ |
| **Claude Haiku 5.5 + Browsy** | **18 of 21 correct** | **99 seconds** | **949K** | **10¢** |
| Claude Sonnet 5.6 | 20 of 21 correct | 45 seconds | 113K | 26¢ |
| **Claude Sonnet 5.6 + Browsy** | **20 of 21 correct** | **26 seconds** | **41K** | **10¢** |

A form counts as correct when every box matches the answer key. The forms are saved copies from FormFactory, a set made by other researchers, and nothing was submitted.

Each model filled out each form once per setup, so a difference of a form or two doesn't mean much. Qwen4 35B ran on an Asus Ascent GX10 with its thinking turned off. The Claude models ran on Anthropic's servers and could think when they wanted to. Costs use Anthropic's list prices from December 23, 2026, with no caching discount. All of these runs used a small fix to NOCA, described in [issue #120](https://github.com/NVIDIA/NOCA/issues/120).

The [full write-up](https://openfrontiers.xyz/articles/agents-still-have-to-learn-the-old-internet/) has the rest of the tests.

## Try it

You need [uv](https://docs.astral.sh/uv/) and a Chrome-based browser.

**1. Open a browser that Browsy can connect to.** Use a separate profile, as below. Any program on your computer can control this browser while it's open, so don't sign in to anything you care about.

```bash
# Linux
google-chrome --remote-debugging-port=9222 --user-data-dir=/tmp/browsy-profile

# macOS
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --remote-debugging-port=9222 --user-data-dir=/tmp/browsy-profile
```

```powershell
# Windows
& "C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9222 --user-data-dir="$env:TEMP\browsy-profile"
```

**2. Add Browsy to your agent.** Most agents that support MCP take a block like this:

```json
{
  "mcpServers": {
    "browsy": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/GhostPeony/browsy", "browsy"]
    }
  }
}
```

In Claude Code, it's one line:

```bash
claude mcp add browsy -- uvx --from git+https://github.com/GhostPeony/browsy browsy
```

**3. Open a form in that browser and ask your agent to fill it out.** The 20 practice forms in [`bench/forms`](bench/forms) are a safe place to start. They're made up, and nothing you type goes anywhere.

If your browser uses another address, set `BROWSY_CDP_URL`. The default is `http://127.0.0.1:9222`.

Install from GitHub as shown. The `browsy-ai` packages on PyPI, npm and crates.io are the original Browsy, which is a different tool.

## Use it with NOCA

We ran these steps on a new NOCA v0.0.1 sandbox linked to a new Multipass VM, with NOCA's default settings.

1. Install Browsy inside the VM: `python3 -m venv ~/browsy && ~/browsy/bin/pip install git+https://github.com/GhostPeony/browsy`
2. Start NOCA's browser by giving it any browser task. It listens on port 35427 unless you changed it. To check, run this inside the VM: `ps -eo args | grep -o "remote-debugging-port=[0-9]\+" | head -1`
3. On the host, connect the two, using your own VM and sandbox names:

   ```bash
   noca mcp add browsy --command "$(which multipass)" --execution-host host \
     --summary "Read and fill web forms in the open browser. Use it for any web form. It never submits." \
     -- exec YOUR_VM -- env BROWSY_CDP_URL=http://127.0.0.1:35427 /home/ubuntu/browsy/bin/browsy
   noca sandbox mcp sync YOUR_SANDBOX
   ```

4. From a copy of this repo, add the skill that tells NOCA when to use it: `noca sandbox skill upload YOUR_SANDBOX ./noca/fill-web-forms`
5. Check that NOCA can reach it: `noca mcp check browsy --sandbox YOUR_SANDBOX` should report 2 tools. Then ask NOCA to fill out the dog license on [browsy.dev](https://browsy.dev).

In our tests, NOCA v0.0.1 often stopped early when its browser turned down a command, even though nothing had gone wrong on the page. [Issue #120](https://github.com/NVIDIA/NOCA/issues/120) has the cause and a suggested fix.

## What to know first

- Check the form before you submit it. In our tests the agent still made mistakes, usually in a box or two.
- Browsy reads the values on the page, so your agent and its model see them. It doesn't show passwords.
- It can't read every page. If it finds no boxes, let your agent use its normal browser tools.

If a public form gives it trouble, [open an issue](https://github.com/GhostPeony/browsy/issues) with the link, or write to hello@openfrontiers.xyz. Please leave out personal details.

## Work on it

```bash
uv run pytest            # needs a Chrome-based browser
python bench/run.py --check
```

## The original Browsy

The first Browsy was a browser engine written in Rust. Its code is on the [`v1` branch](https://github.com/GhostPeony/browsy/tree/v1).

## License

MIT
