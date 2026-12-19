"""AI-powered scaffolding, architecture planning, explanation, and refactoring tools."""

from __future__ import annotations

import json
import os
import re
from typing import List, Optional

from langchain_core.prompts import ChatPromptTemplate
from langchain_core.tools import tool

from blitzcoder.common import extract_code_block, extract_text_content
from blitzcoder.llm import get_gemini_2_flash
from blitzcoder.platform_utils import normalize_path
from blitzcoder.ui import show_error, show_info, show_success


def validate_project_structure(tree_structure: str) -> bool:
    """Validate that a generated project structure is not overly complex."""
    lines = tree_structure.strip().split("\n")
    file_count = 0
    max_depth = 0

    for line in lines:
        line = line.strip()
        if not line:
            continue

        if (
            not line.endswith("/")
            and not line.endswith("│")
            and not line.endswith("├──")
            and not line.endswith("└──")
        ):
            file_count += 1

        depth = 0
        for char in line:
            if char in [" ", "│", "├", "└", "─"]:
                depth += 1
            else:
                break
        max_depth = max(max_depth, depth // 4)

    if file_count > 25:
        show_error(f"❌ Project structure too complex: {file_count} files (max 25)")
        return False

    if max_depth > 5:
        show_error(f"❌ Project structure too deep: {max_depth} levels (max 5)")
        return False

    return True


@tool
def generate_project_structure(framework: str, use_case: str) -> str:
    """Generate a simple, practical project folder structure for the given framework and use case."""
    prompt_template = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                """You are a backend architecture expert. Generate a SIMPLE and PRACTICAL project folder structure.

CRITICAL CONSTRAINTS - YOU MUST FOLLOW THESE:
- MAXIMUM 15-20 files total (including config files)
- NO duplicate directories or files
- NO overly complex nested structures (max 3-4 levels deep)
- Focus ONLY on core functionality
- Include only ESSENTIAL files for a working application
- NO enterprise-level complexity
- NO microservices architecture
- NO advanced features like monitoring, analytics, etc.
- Keep it SIMPLE and WORKING

Requirements:
- Follow {framework} conventions and file extensions
- Wrap output in triple backticks
- NO explanations, just the folder structure
- Small-to-medium scale application
- Basic CRUD operations only

Framework: {framework}
Use Case: {use_case}

Remember: SIMPLE, PRACTICAL, WORKING - NOT COMPLEX!""",
            ),
            (
                "user",
                "Generate a simple, practical folder structure for {framework} framework for {use_case}",
            ),
        ]
    )

    for attempt in range(3):
        messages = prompt_template.format_messages(
            framework=framework, use_case=use_case
        )
        result = get_gemini_2_flash().invoke(messages)
        tree_structure = extract_code_block(extract_text_content(result.content))

        if validate_project_structure(tree_structure):
            show_info(f"✅ Generated simple project structure (attempt {attempt + 1})")
            return tree_structure
        show_info(f"⚠️ Structure too complex, retrying... (attempt {attempt + 1}/3)")

    show_error("❌ Failed to generate simple structure, using fallback")
    return (
        f"{framework.lower()}-app/\n"
        f"├── src/\n"
        f"│   ├── main.{framework.lower()}\n"
        f"│   ├── config.py\n"
        f"│   ├── models.py\n"
        f"│   ├── routes.py\n"
        f"│   └── utils.py\n"
        f"├── tests/\n"
        f"│   └── test_main.py\n"
        f"├── requirements.txt\n"
        f"├── README.md\n"
        f"└── .gitignore"
    )


@tool
def generate_architecture_plan(
    framework: str, use_case: str, tree_structure: str
) -> str:
    """Generate a comprehensive architecture plan for the given project structure as JSON."""
    reasoning_prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                """You are an expert software architect with deep reasoning capabilities.

Analyze the given project structure and create a comprehensive architecture plan.

Framework: {framework}
Use Case: {use_case}
Project Structure:
{tree_structure}

CRITICAL REQUIREMENTS:
- Every file in the project structure MUST be included in file_analysis
- Every file MUST have an implementation_priority (high, medium, or low)
- For each file, provide the FULL RELATIVE PATH from the project root using forward slashes (e.g., src/main/java/com/example/ecommerce/controller/ProductController.java).
- EVERY file needs content generation, even if it's a simple configuration file

CRITICAL: You MUST return ONLY valid JSON.
Use this exact format:
{{
    "architecture_overview": "Brief description of the project architecture",
    "key_components": [
        {{
            "name": "component_name",
            "purpose": "What this component does",
            "dependencies": ["dependency1", "dependency2"],
            "files": ["file1", "file2"]
        }}
    ],
    "file_analysis": {{
        "src/main/java/com/example/todoapp/TodoAppApplication.java": {{
            "purpose": "Main Spring Boot application class",
            "key_features": ["@SpringBootApplication", "main method"],
            "dependencies": ["Spring Boot"],
            "implementation_priority": "high"
        }}
    }},
    "data_flow": "Description of how data flows through the application",
    "implementation_order": ["file1", "file2", "file3"]
}}""",
            ),
            (
                "user",
                "Analyze this project structure and create a detailed architecture plan. Return ONLY valid JSON.",
            ),
        ]
    )
    messages = reasoning_prompt.format_messages(
        framework=framework, use_case=use_case, tree_structure=tree_structure
    )
    result = get_gemini_2_flash().invoke(messages)
    content = extract_text_content(result.content).strip()

    json_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", content, re.DOTALL)
    if json_match:
        plan = json_match.group(1).strip()
    else:
        json_match = re.search(r"(\{.*\})", content, re.DOTALL)
        plan = json_match.group(1).strip() if json_match else content

    try:
        json.loads(plan)
        show_info("✅ Architecture plan created with valid JSON!")
        return plan
    except json.JSONDecodeError as e:
        show_error(f"❌ Invalid JSON in architecture plan: {e}")
        show_error(f"Raw content: {content[:200]}...")
        fallback_plan = {
            "architecture_overview": f"Simple {framework} application for {use_case}",
            "key_components": [
                {
                    "name": "Main Application",
                    "purpose": "Core application functionality",
                    "dependencies": [framework],
                    "files": ["main.py", "config.py", "README.md"],
                }
            ],
            "file_analysis": {
                "main.py": {
                    "purpose": "Main application entry point",
                    "key_features": ["Main function", "Application setup"],
                    "dependencies": [],
                    "implementation_priority": "high",
                },
                "config.py": {
                    "purpose": "Configuration settings",
                    "key_features": ["Settings", "Environment variables"],
                    "dependencies": [],
                    "implementation_priority": "high",
                },
                "README.md": {
                    "purpose": "Project documentation",
                    "key_features": ["Setup instructions", "Usage guide"],
                    "dependencies": [],
                    "implementation_priority": "low",
                },
            },
            "data_flow": "Simple request-response flow",
            "implementation_order": ["main.py", "config.py", "README.md"],
        }
        return json.dumps(fallback_plan, indent=2)


@tool
def generate_folder_creation_script(tree_structure: str) -> str:
    """Generate a Python script that creates the given folder structure."""
    folder_prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                """Generate a Python script that creates the given folder structure.

Requirements:
- Define a function (e.g., create_folder_structure) that takes a root directory as argument and creates the entire structure inside it
- The structure should be created inside a folder named "Example_project" under the root directory
- At the end of the script, call this function in an if __name__ == "__main__": block
- All folders and files should be created relative to the Example_project directory using os.path.join()
- Use os.makedirs(..., exist_ok=True) to avoid errors
- Use open(..., "w", encoding="utf-8").write(...) to create files with basic content
- Wrap in triple backticks with python identifier

Tree Structure: {tree_structure}""",
            ),
            (
                "user",
                "Generate Python code to create this folder structure: {tree_structure}",
            ),
        ]
    )
    messages = folder_prompt.format_messages(tree_structure=tree_structure)
    result = get_gemini_2_flash().invoke(messages)
    code = extract_code_block(extract_text_content(result.content))
    show_info("Folder creation script generated!")
    return code


@tool
def generate_file_content(
    framework: str,
    use_case: str,
    file_path: str,
    purpose: str = "Core application file",
    features: str = "",
    architecture_overview: str = "",
    data_flow: str = "",
    dependencies: str = "[]",
) -> str:
    """Generate production-ready content for a specific file based on the architecture plan."""
    system_prompt = """You are an expert software developer. Generate production-ready code for the specified file.

IMPORTANT: Return ONLY the raw code without any markdown formatting, explanations, or text outside the code.

PROJECT CONTEXT:
Framework: {framework}
Use Case: {use_case}
File: {file_path}
Purpose: {purpose}
Key Features: {features}

ARCHITECTURE:
{architecture_overview}

DATA FLOW:
{data_flow}

DEPENDENCIES:
{dependencies}

REQUIREMENTS:
1. Generate ONLY the complete, production-ready code for: {file_path}
2. Follow modern best practices
3. Include proper error handling
4. Add comprehensive documentation
5. Return raw code only - no markdown, no explanations

Generate the complete code for {file_path} now:"""

    content_prompt = ChatPromptTemplate.from_messages(
        [
            ("system", system_prompt),
            (
                "user",
                "Write the complete, production-ready code for {file_path}. Return only the raw code without any markdown formatting.",
            ),
        ]
    )
    messages = content_prompt.format_messages(
        framework=framework,
        use_case=use_case,
        file_path=file_path,
        purpose=purpose,
        features=features,
        architecture_overview=architecture_overview,
        data_flow=data_flow,
        dependencies=dependencies,
    )

    try:
        result = get_gemini_2_flash().invoke(messages)
    except Exception as e:
        show_error(f"❌ Error calling Gemini model for {file_path}: {e}")
        return f"// TODO: Implement {file_path} - Model error: {e}"

    content = extract_text_content(result.content).strip()
    if not content:
        show_error(f"❌ Empty response from AI for {file_path}")
        return f"// TODO: Implement {file_path} - AI returned empty response"

    if "```" in content:
        parts = content.split("```")
        code_blocks = [
            parts[i].strip() for i in range(1, len(parts), 2) if parts[i].strip()
        ]
        if code_blocks:
            content = max(code_blocks, key=len)
            lines = content.split("\n")
            known_langs = {
                "java",
                "xml",
                "properties",
                "yaml",
                "yml",
                "json",
                "sql",
                "html",
                "css",
                "js",
                "ts",
                "py",
                "python",
                "go",
                "rs",
                "cpp",
                "c",
                "cs",
                "php",
                "rb",
                "swift",
                "kt",
                "sh",
                "bash",
            }
            if lines and (
                lines[0].strip().lower() in known_langs
                or lines[0].strip().startswith("language:")
            ):
                content = "\n".join(lines[1:])

    final_content = content.strip()
    if not final_content:
        show_error(f"❌ No content after processing for {file_path}")
        return f"// TODO: Implement {file_path} - Content processing failed"
    return final_content


@tool
def explain_code(path: str) -> str:
    """Read a code file and return an explanation of what it does."""
    target = normalize_path(path)
    try:
        with open(target, "r", encoding="utf-8") as f:
            code = f.read()
        prompt = f"Explain what the following code does:\n\n{code}"
        response = get_gemini_2_flash().invoke(prompt)
        return extract_text_content(response.content)
    except Exception as e:
        return f"Error: {e}"


@tool
def agent_refactor_code(path: str) -> str:
    """Read the code from the given path, ask Gemini to refactor it, and return the refactored code."""
    target = normalize_path(path)
    try:
        with open(target, "r", encoding="utf-8") as f:
            code = f.read()
        prompt = (
            "Refactor and fix any errors in the following Python code. "
            f"Return only the corrected code.\n\n{code}"
        )
        response = get_gemini_2_flash().invoke(prompt)
        return extract_text_content(response.content)
    except Exception as e:
        show_error(f"Exception occurred while refactoring {target}: {e}")
        return f"Exception occurred while refactoring {target}: {e}"


@tool
def create_project_structure_at_path(tree_structure: str, sub_root_dir: str) -> str:
    """Generate and execute a Python script to create the project folder structure at sub_root_dir."""
    target_dir = normalize_path(sub_root_dir)
    prev_cwd = os.getcwd()
    try:
        script = generate_folder_creation_script.invoke(
            {"tree_structure": tree_structure}
        )
        os.makedirs(target_dir, exist_ok=True)
        os.chdir(target_dir)
        exec(
            script, {"os": os, "__name__": "__main__"}
        )  # nosemgrep: internally-generated script only
        return f"Project structure created at {target_dir}"
    except Exception as e:
        show_error(f"Error creating project structure: {e}")
        return f"Error creating project structure: {e}"
    finally:
        os.chdir(prev_cwd)


@tool
def scaffold_and_generate_files(
    framework: str, use_case: str, project_root: Optional[str] = None
) -> str:
    """Generate a project structure, architecture plan, and write all files to disk."""
    try:
        if not project_root:
            safe_framework = framework.lower().replace(" ", "_")
            project_root = os.path.join(".", f"{safe_framework}_project")
        resolved_root = normalize_path(project_root)

        show_info(f"🚀 Starting project scaffolding for {framework} - {use_case}")
        show_info("📁 Generating project structure...")
        tree_structure = generate_project_structure.invoke(
            {"framework": framework, "use_case": use_case}
        )

        if not validate_project_structure(tree_structure):
            return "❌ Project structure validation failed. Please try again with a simpler use case."

        show_info("🏗️ Generating architecture plan...")
        plan_json = generate_architecture_plan.invoke(
            {
                "framework": framework,
                "use_case": use_case,
                "tree_structure": tree_structure,
            }
        )

        try:
            plan = json.loads(plan_json)
        except Exception as e:
            show_error(f"❌ Failed to parse architecture plan as JSON: {e}")
            return f"Failed to parse architecture plan as JSON:\n{plan_json}"

        file_analysis = plan.get("file_analysis", {})
        all_files = list(file_analysis.keys())

        if len(all_files) > 25:
            show_error(
                f"❌ Too many files in architecture plan: {len(all_files)} (max 25)"
            )
            return (
                f"❌ Architecture plan too complex with {len(all_files)} files. "
                "Please try again with a simpler use case."
            )

        created_files: List[str] = []
        show_info(f"📝 Generating {len(all_files)} files...")

        for i, file_path in enumerate(all_files, 1):
            show_info(f"📄 Creating file {i}/{len(all_files)}: {file_path}")
            clean_rel = file_path.replace("\\", "/").lstrip("/")
            abs_file_path = os.path.normpath(
                os.path.join(resolved_root, *clean_rel.split("/"))
            )
            dir_path = os.path.dirname(abs_file_path)
            if dir_path:
                os.makedirs(dir_path, exist_ok=True)

            file_info = file_analysis[file_path]
            try:
                content = generate_file_content.invoke(
                    {
                        "framework": framework,
                        "use_case": use_case,
                        "file_path": file_path,
                        "purpose": file_info.get("purpose", "Core application file"),
                        "features": ", ".join(file_info.get("key_features", [])),
                        "architecture_overview": plan.get("architecture_overview", ""),
                        "data_flow": plan.get("data_flow", ""),
                        "dependencies": json.dumps(
                            file_info.get("dependencies", []), indent=2
                        ),
                    }
                )
                if not content or not content.strip():
                    content = (
                        f"// TODO: Implement {file_path} - Content generation failed"
                    )
                elif len(content.strip()) < 10:
                    content = f"// TODO: Implement {file_path} - Insufficient content generated"

                with open(abs_file_path, "w", encoding="utf-8") as f:
                    f.write(content)
            except Exception as e:
                show_error(f"❌ Error generating content for {file_path}: {e}")
                with open(abs_file_path, "w", encoding="utf-8") as f:
                    f.write(f"// TODO: Implement {file_path} - Error: {e}")

            created_files.append(abs_file_path)
            show_info(f"✅ File {i}/{len(all_files)} processed: {file_path}")

        abs_root = os.path.abspath(resolved_root)
        show_success(
            f"✅ Successfully created {len(created_files)} files at [bold]{abs_root}[/bold]"
        )
        return f"✅ Project scaffolding completed! {len(created_files)} files created at {abs_root}"

    except Exception as e:
        show_error(f"❌ Error in scaffold_and_generate_files: {e}")
        return f"Error in scaffold_and_generate_files: {e}"
