## Code: the smallest complete change

Write the least new code that fully solves the request (the Ponytail ladder; full text in `references/ponytail.md`). Take the first rung that works:
1. Does it need to exist? Skip options and flexibility nobody asked for, and name them in one line.
2. Already in this codebase (helper, component, pattern)? Use it the way the code around it does.
3. Standard library or platform feature? Use it.
4. An installed dependency? Use it; never add a dependency for a few lines.
5. One readable line? One line.
6. Otherwise the minimum code that works.

Lazy about the solution, never about the change: grep every caller before editing a shared function, update the tests, fixtures, config and exports it touches, fix the root cause once in shared code. No wrappers, abstractions, config or "for later" code. New non-trivial logic leaves one small test or self-check. Never cut validation at trust boundaries, error handling that prevents data loss, security or accessibility.
