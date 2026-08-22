import os
from pathlib import Path
import textwrap

"""
This script generates an AI-optimized SDK folder for TaskTonic consumers.
It also automatically generates the local .windsurfrules and .clinerules files 
for AI IDE agents (like Cascade and Roo-Code) in the project root.
"""

# --- CONFIGURATION ---
GENERATE_ROOT_RULES = True
GENERATE_AI_SDK = True

# Centralized rules content to keep local IDEs and web SDK perfectly synchronized.
RULES_CONTENT = textwrap.dedent(
    """\
    # TaskTonic Framework - AI Coding Guidelines & System Rules

    ## 1. Core Framework Identity & Documentation
    You are coding in the TaskTonic concurrency framework.
    * **Consult the Docs:** For deeper architectural understanding, component details, 
      and syntax, always refer to `api.md` and `code.md`.
    * **Consult the Examples:** Before implementing complex logic, always check `examples.md` 
      for reference implementations.

    ## 2. The "Sparkling" Mental Model (Crucial)
    You MUST shift your mindset from traditional procedural or async Python:
    * **FIFO Queuing:** Calling a sparkle method (e.g., `self.ttsc__do_work()`) does NOT execute it 
      immediately. It places a work order in a FIFO queue. The Catalyst executes these sequentially.
    * **Atomic Execution:** Code is executed in small, atomic, non-interruptible units called "Sparkles". 
      Within the same Catalyst, a Sparkle is NEVER interrupted. 
    * **No Locks Needed:** Because execution is atomic and sequential within a Catalyst, `threading.Lock` 
      is completely unnecessary and forbidden. Avoid sharing mutable data across different Catalysts.
    * **No traditional Async:** NEVER use `asyncio` or `await` in user application code. 
    * **No Sleeping:** NEVER block threads with `time.sleep()` or heavy while-loops. 
      Use `ttTimer` components instead.
    * **Heavy CPU Tasks:** Chunk them into smaller Sparkles using iterators, or spawn a dedicated 
      `ttCatalyst` that runs in its own thread.

    ## 3. Naming Conventions (The Auto-Router)
    TaskTonic uses introspection to route methods. You MUST use these exact prefixes:
    * `ttsc__<name>`: Command (Public request for an action).
    * `ttse__<name>`: Event (Reactive trigger, e.g., timer, network data).
    * `tts__<name>`: Internal (Private logic chunking).
    * `_ttss__<name>`: System (Lifecycle hooks, do not use for app logic).
    * `ttqt__<name>` / `tttk__<name>`: UI binding sparkles.

    ## 4. The State Machine Paradigm
    Every `ttTonic` is a built-in state machine.
    * **Transitioning:** Use `self.to_state('state_name')` to change states. 
      NEVER use boolean flags for flow control.
    * **State-Bound Sparkles:** Prefix sparkles with the state to isolate logic.
      Format: `ttse_<state>__<name>`.
    * **Entry/Exit Events:** Utilize `ttse_<state>__on_enter(self)` and `ttse_<state>__on_exit(self)`.
    * **Exception:** Don't use state machines if you strictly don't need them.

    ## 5. Lifecycle & Timers
    * **Startup:** Use `ttse__on_start(self)` as the entry point after initialization.
    * **Timers:** Use `ttTimerSingleShot`, `ttTimerRepeat`, etc. NEVER specify a callback manually. 
      Rely on automatic `sparkle_back` routing.
    * **Shutdown:** ALWAYS use `self.ttsc__finish()` to stop a Tonic gracefully. 
      Perform cleanup in `ttse__on_finished(self)`.

    ## 6. Shared Data (The ttStore)
    * Use `ttStore` and `Item` objects for reactive, shared state and data.
    * Leverage `StoreLink` for alias trees and `*` or `**` for wildcard subscriptions.

    ## 7. Strict Code Formatting
    * **Language:** All code, variables, comments, and logs MUST be in English.
    * **Line Length Limit:** Enforce a strict maximum line length of 120 characters.
    * **If-Statement Syntax:** NEVER place execution statements on the same line after an 'if' colon. 
      The executed statement MUST be placed on a new, appropriately indented line.
    """
)


def write_rules_file(output_path):
    """
    Writes the centralized rules content to the specified path.
    """
    try:
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(RULES_CONTENT)
        print(f"  + Generated rules file: {output_path}")
    except Exception as e:
        print(f"  ! Error writing rules to {output_path}: {e}")


def bundle_directory(root_dir, target_folder, output_filepath):
    """
    Bundles all valid text-based files recursively into a markdown file.
    """
    target_dir = os.path.join(root_dir, target_folder)

    if not os.path.exists(target_dir):
        print(f"  ! Directory '{target_folder}' not found. Skipping.")
        return

    exclude_dirs = {'.pytest_cache', '__pycache__', '.venv', 'ai_sdk'}
    valid_extensions = {'.py', '.md', '.txt'}
    processed_count = 0

    try:
        with open(output_filepath, 'w', encoding='utf-8') as outfile:
            outfile.write(f"# TaskTonic {target_folder.capitalize()}\n\n")

            for root, dirs, files in os.walk(target_dir):
                valid_dirs = [d for d in dirs if d not in exclude_dirs]
                dirs[:] = valid_dirs

                for file_name in files:
                    if any(file_name.endswith(ext) for ext in valid_extensions):
                        file_path = os.path.join(root, file_name)
                        relative_path = os.path.relpath(file_path, root_dir)

                        outfile.write(f"## `File: {relative_path}`\n")
                        ext = os.path.splitext(file_name)[1][1:].lower()
                        syntax = "python" if ext == "py" else "markdown"

                        if syntax != 'markdown':
                            outfile.write(f"```{syntax}\n")

                        with open(file_path, 'r', encoding='utf-8') as f_content:
                            outfile.write(f_content.read())

                        if syntax != 'markdown':
                            outfile.write("\n```\n\n")
                        else:
                            outfile.write("\n\n---\n\n")

                        print(f"       + file: {relative_path}")
                        processed_count += 1

        relative_out = os.path.relpath(output_filepath, root_dir)
        print(f"  + Bundled {processed_count} files into: {relative_out}")

    except Exception as e:
        print(f"  ! Error bundling {target_folder}: {e}")


def generate_unified_api_doc(root_dir, output_filepath):
    """
    Generates a single unified api.md starting with the main API reference,
    followed by a clear separation and all other user documentation files.
    """
    try:
        with open(output_filepath, 'w', encoding='utf-8') as outfile:
            outfile.write("# TaskTonic Unified API & Documentation Reference\n\n")
            processed_count = 0

            # 1. Prioritize the main API reference file
            primary_api_path = os.path.join(root_dir, 'docs', 'UnderTheHood', '200 - TaskTonic api reference.md')

            if os.path.exists(primary_api_path):
                relative_path = os.path.relpath(primary_api_path, root_dir)
                outfile.write(f"## `File: {relative_path}`\n\n")
                with open(primary_api_path, 'r', encoding='utf-8') as f:
                    outfile.write(f.read())
                outfile.write("\n\n---\n\n")
                print(f"       + primary api file: {relative_path}")
                processed_count += 1
            else:
                print(f"  ! Primary API reference not found at: {primary_api_path}")

            # 2. Append all other markdown documentation files
            docs_dir = os.path.join(root_dir, 'docs')
            if os.path.exists(docs_dir):
                outfile.write("# Additional User Documentation & Guides\n\n")

                for root, dirs, files in os.walk(docs_dir):
                    for file_name in files:
                        if file_name.endswith('.md'):
                            file_path = os.path.join(root, file_name)
                            # Skip the primary api reference if it matches, to prevent duplication
                            if os.path.abspath(file_path) == os.path.abspath(primary_api_path):
                                continue

                            relative_path = os.path.relpath(file_path, root_dir)
                            outfile.write(f"## `File: {relative_path}`\n\n")
                            with open(file_path, 'r', encoding='utf-8') as f:
                                outfile.write(f.read())
                            outfile.write("\n\n---\n\n")
                            print(f"       + doc file: {relative_path}")
                            processed_count += 1

            relative_out = os.path.relpath(output_filepath, root_dir)
            print(f"  + Bundled {processed_count} documentation files into unified: {relative_out}")

    except Exception as e:
        print(f"  ! Error generating unified API doc: {e}")


def generate_ai_sdk(root_dir, output_dir):
    """
    Creates an AI SDK directory containing split context files.
    """
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    print(f"--- Generating AI SDK in: {output_dir} ---")
    write_rules_file(os.path.join(output_dir, 'rules.md'))

    print("  > Processing Unified API & Documentation Reference...")
    generate_unified_api_doc(root_dir, os.path.join(output_dir, 'api.md'))

    tonic_code_dir = os.path.join(root_dir, 'TaskTonic')
    if os.path.exists(tonic_code_dir):
        print("  > Processing Framework Source Code...")
        bundle_directory(root_dir, 'TaskTonic', os.path.join(output_dir, 'code.md'))

    print("  > Processing Examples...")
    bundle_directory(root_dir, 'examples', os.path.join(output_dir, 'examples.md'))

    print("  > Processing Tests...")
    bundle_directory(root_dir, 'testing', os.path.join(output_dir, 'tests.md'))

    print("--- AI SDK Generation Complete! ---\n")


if __name__ == "__main__":
    current_directory = os.getcwd()

    if GENERATE_ROOT_RULES:
        print("--- Generating AI agent rules in project root ---")
        write_rules_file(os.path.join(current_directory, '.windsurfrules'))
        write_rules_file(os.path.join(current_directory, '.clinerules'))
        print("--- Root rules generation complete! ---\n")

    if GENERATE_AI_SDK:
        sdk_directory = os.path.join(current_directory, "ai_sdk")
        generate_ai_sdk(current_directory, sdk_directory)
