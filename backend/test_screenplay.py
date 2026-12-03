import asyncio
import json
import time

from pathlib import Path

from screenplay.story_bible import generate_story_bible

from screenplay.outline import generate_scene_outline

from screenplay.writer import write_screenplay_scene


async def main():

    start = time.perf_counter()

    project = {
        "title": "The Last Take",
        "genre": "Romantic Comedy",

        "story": (
            "An independent filmmaker falls in love "
            "with his lead actress during the making "
            "of his first short film."
        ),

        "budget": 50000,

        "runtime": 5,

        "production_type": "Short Film",

        "screenplay_language": "English",

        "dialogue_language": "Hindi and Hinglish",

        "creative_instructions": (
            "Realistic dialogues, emotional depth, "
            "limited locations, natural performances "
            "and a memorable romantic ending."
        )
    }

    output_path = (
        Path(__file__).resolve().parent
        / "data"
        / "screenplay_test.json"
    )

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    result = {
        "project": project,
        "story_bible": {},
        "outline": [],
        "screenplay": []
    }

    def save_progress():

        temporary_path = output_path.with_suffix(".tmp")

        temporary_path.write_text(
            json.dumps(
                result,
                indent=4,
                ensure_ascii=False
            ),
            encoding="utf-8"
        )

        temporary_path.replace(output_path)

    print("\n========== STORY BIBLE ==========\n")

    bible = await generate_story_bible(project)

    result["story_bible"] = bible

    save_progress()

    print(
        json.dumps(
            bible,
            indent=4,
            ensure_ascii=False
        )
    )

    print("\n========== SCENE OUTLINE ==========\n")

    outline = await generate_scene_outline(
        project,
        bible
    )

    result["outline"] = outline

    save_progress()

    print(
        json.dumps(
            outline,
            indent=4,
            ensure_ascii=False
        )
    )

    print("\n========== SCREENPLAY ==========\n")

    continuity = []

    for index, scene_outline in enumerate(outline):

        next_scene = (
            outline[index + 1]
            if index + 1 < len(outline)
            else None
        )

        scene = await write_screenplay_scene(
            project=project,
            story_bible=bible,
            scene_outline=scene_outline,
            previous_scenes=continuity,
            next_scene=next_scene
        )

        result["screenplay"].append(scene)

        continuity.append({
            "scene_number": scene["scene_number"],
            "summary": scene["continuity_summary"]
        })

        save_progress()

        print(
            f"\nSCENE {scene['scene_number']}"
        )

        print(scene["heading"])

        for block in scene["blocks"]:

            block_type = block["type"]
            text = block["text"]

            if block_type == "character":

                print(f"\n{' ' * 24}{text.upper()}")

            elif block_type == "dialogue":

                print(f"{' ' * 12}{text}")

            elif block_type == "parenthetical":

                print(f"{' ' * 18}({text})")

            elif block_type == "camera":

                print(f"\nCAMERA: {text}")

            elif block_type == "transition":

                print(f"\n{' ' * 35}{text}")

            else:

                print(f"\n{text}")

    elapsed = time.perf_counter() - start

    result["execution_time"] = round(
        elapsed,
        2
    )

    result["total_scenes"] = len(
        result["screenplay"]
    )

    save_progress()

    print("\n========== TEST COMPLETED ==========")

    print(f"Total scenes: {result['total_scenes']}")

    print(
        f"Execution time: "
        f"{result['execution_time']} seconds"
    )

    print(f"Saved to: {output_path}")


if __name__ == "__main__":

    asyncio.run(main())