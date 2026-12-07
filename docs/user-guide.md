# User Guide

## Setup

Install the plugin in Obsidian Desktop (1.11.5 or later) and enable **Markdown Quiz Generator** under **Settings → Community plugins**.

In the plugin settings, choose a backend connection:

- **Local Docker:** Run the backend on your computer.
- **Remote Docker Server:** Connect to a backend running on another computer or server.

Click **Connect**, then **Test Connection**.

See the [README](../README.md) for local setup or the [deployment guide](deployment.md) for server setup.

## Adding study material

Add `#quiz` to any note you want to study from. Additional tags can be used to organize and filter questions.

Use `Term::Definition` for multiple-choice questions and Python code blocks for coding exercises.

Example:

````markdown
#quiz #Biology/Transport

Diffusion::Movement of particles from higher to lower concentration.

```python
distance = 12
time = 3
print(distance / time)
```
````

## Multiple-choice quizzes

1. Open the Quiz pane using the brain icon.
2. Select **Multiple Choice**.
3. Choose any filters and the question direction.
4. Start the quiz and select an answer.
5. Review your results at the end.

If a question fails to generate, you can retry or skip it.

## Python practice

1. Select **Coding** in the Quiz pane or click **Practice this code** beside a Python code block.
2. Choose a difficulty.
3. Fill in the missing code and click **Run answer**.
4. Review the results and retry if needed.

If the program requires input, you will be prompted to enter it. Your original code remains unchanged.

## Saving and reviewing progress

Quiz progress is automatically saved on the backend. Reopen the Quiz pane to resume a session.

Use **Practice next due term** in the command palette to review material through spaced repetition.

Each Obsidian installation maintains separate notes and progress, even when connected to the same server account.

If the connection is lost, reconnect and retry.
