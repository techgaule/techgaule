"""add lesson content for learning modules

Revision ID: c9e1a4b7d203
Revises: b72e1fa4c5d6
Create Date: 2026-12-03

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c9e1a4b7d203"
down_revision: Union[str, None] = "b72e1fa4c5d6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "learning_modules",
        sa.Column("content_markdown", sa.Text(), nullable=False, server_default=""),
    )
    connection = op.get_bind()
    modules = {
        "orientation": (
            "Getting oriented",
            "# Start with an authorized learning environment\n\n"
            "This path, **{title}**, is about {description}\n\n"
            "## Learning approach\n\n"
            "Read each lesson, try the observation steps in a lab or system you own, "
            "and keep brief notes about what you observed and why it matters. You do "
            "not need to run tools against public systems to complete this path.\n\n"
            "## Safety rules\n\n"
            "- Work only in systems you own or have explicit permission to test.\n"
            "- Use sample files and isolated labs for hands-on practice.\n"
            "- Stop if an exercise reaches data or systems outside its stated scope.\n"
            "- Record the evidence for a conclusion; do not collect unrelated personal data.\n\n"
            "## Before you continue\n\n"
            "Write down one question you want this path to answer and one safe, local "
            "environment where you can practice."
        ),
        "core-concepts": (
            "Core concepts",
            "# A repeatable way to investigate\n\n"
            "Use this simple workflow while studying **{title}**:\n\n"
            "1. **Define scope.** Identify the device, file, service, or sample that you "
            "are allowed to examine.\n"
            "2. **Observe first.** Record the starting state and the exact evidence you "
            "can see.\n"
            "3. **Form a question.** State what you expect to learn before changing anything.\n"
            "4. **Make one controlled check.** Use a documented tool or a basic system "
            "inspection on the authorized sample.\n"
            "5. **Explain the result.** Separate what the evidence shows from what you "
            "are inferring.\n"
            "6. **Reduce risk.** When you find a weakness, describe a practical defensive "
            "step and how you would confirm it helped.\n\n"
            "## Notes to keep\n\n"
            "Record the question, environment, steps, observations, and conclusion. "
            "Avoid copying secrets or personal data into your notes. The path description "
            "is: {description}"
        ),
        "knowledge-check": (
            "Knowledge check",
            "# Check your understanding\n\n"
            "Use your own words. These prompts are for reflection; they do not require "
            "testing a public service.\n\n"
            "1. What is the authorized scope of the exercise you chose?\n"
            "2. Which observation is direct evidence, and which part of your conclusion "
            "is an inference?\n"
            "3. What safe next step would help confirm the result?\n"
            "4. What change could reduce the risk, and how would you check that change?\n\n"
            "If a prompt is difficult, revisit **Core concepts** and write down the "
            "specific question you still have. Finishing this lesson marks your progress; "
            "it is not a certification or a substitute for supervised practice."
        ),
    }
    paths = connection.execute(
        sa.text("SELECT id, title, description FROM learning_paths")
    ).mappings()
    for path in paths:
        for slug, (title, template) in modules.items():
            connection.execute(
                sa.text(
                    "UPDATE learning_modules SET title = :title, content_markdown = :content "
                    "WHERE learning_path_id = :path_id AND slug = :slug "
                    "AND content_markdown = ''"
                ),
                {
                    "title": title,
                    "content": template.format(
                        title=path["title"], description=path["description"]
                    ),
                    "path_id": path["id"],
                    "slug": slug,
                },
            )


def downgrade() -> None:
    op.drop_column("learning_modules", "content_markdown")
