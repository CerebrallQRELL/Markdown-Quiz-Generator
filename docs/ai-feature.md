# AI Features

## What the AI Does

The purpose of AI in this project is to reduce the amount of time users spend turning their notes into interactive study material.

For multiple-choice questions, the AI takes a term and its definition and generates three incorrect answers, known as distractors. The correct answer always comes from the user's notes.

For Python exercises, the AI generates variations of existing code examples by suggesting changes to variables, values, and other elements. It can also select which parts of the code to remove to create fill-in-the-blank questions.

## Models and Services Used

The project uses Ollama to run AI models locally.

The models used during testing were:

- **Qwen2.5 3B:** Generates and reviews multiple-choice answers.
- **Qwen2.5-Coder 7B:** Generates Python code variations and selects blanks.

Users can also configure an external API provider instead of using Ollama.

## How Failure Is Handled

The backend checks AI-generated content before presenting it to the user. Multiple-choice answers are checked for duplicates, relevance, and ambiguity. Python code is validated and executed inside an isolated Docker sandbox.

If the AI produces an invalid response, the system attempts to regenerate the content or use an alternative generation method. users can also retry or skip questions.

## Evaluation Results

All executed tests passed successfully.

| Test Suite | Passed | Failed | Skipped |
| --- | ---: | ---: | ---: |
| Python backend | 236 | 0 | 0 |
| Obsidian plugin | 10 | 0 | 0 |
| **Total** | **246** | **0** | **0** |

The tests cover question generation, validation, code execution, and failure handling. The results demonstrate that the system functions as expected under the tested conditions.

## Known Limitations

AI models do not always understand the context of a user's notes. They can generate misleading answers, ambiguous questions, or unsuitable code variations.

Although the backend validates generated content, it cannot guarantee that every question is accurate or educationally useful. Passing automated tests does not guarantee that all future AI-generated content will be correct.

## Ethical Considerations

**Bias:** AI models can reflect biases in their training data, which may influence generated questions and answers.

**Privacy:** Using Ollama keeps study content on the deployment host. Using an external AI provider requires sending relevant study content to that provider.

**Incorrect results:** Incorrect or misleading questions could affect a users's understanding of the material or their recorded mastery. Users can regenerate or skip questionable exercises and refer back to their original notes.