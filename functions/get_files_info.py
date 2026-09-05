import os

from google.genai import types

from functions.helpers import log_errors, validate_path


@log_errors
def get_files_info(working_directory: str, directory: str = ".") -> str:
    """List a directory inside the sandbox, one line per entry.

    The heading names the directory that was actually listed. It used to say
    "Result for current directory:" whatever was asked for, so listing `pkg`
    produced a heading claiming otherwise -- and that heading goes straight into
    the model's context, where it is the only label on the listing.

    Entries come back sorted, because `os.listdir` order is arbitrary and the
    model reads this: two identical calls should not produce two different
    contexts. An entry whose size cannot be read -- a broken symlink is the
    usual case -- is listed rather than taking the whole call down with it.
    """
    target_dir = validate_path(working_directory, directory, action="list")
    if not os.path.isdir(target_dir):
        raise Exception(f'"{directory}" is not a directory')
    label = "the working directory" if directory in (".", "") else f'"{directory}"'
    output = f"Result for {label}:\n"
    for item in sorted(os.listdir(target_dir)):
        path = os.path.join(target_dir, item)
        is_dir = os.path.isdir(path)
        try:
            size = os.path.getsize(path)
        except OSError as error:
            output += f" - {item}: unreadable ({error.strerror}), is_dir={is_dir}\n"
            continue
        output += f" - {item}: file_size={size} bytes, is_dir={is_dir}\n"
    return output


schema_get_files_info = types.FunctionDeclaration(
    name="get_files_info",
    description="Lists files in a specified directory relative to the working directory, providing file size and directory status",
    parameters=types.Schema(
        type=types.Type.OBJECT,
        properties={
            "directory": types.Schema(
                type=types.Type.STRING,
                description="Directory path to list files from, relative to the working directory (default is the working directory itself)",
            ),
        },
    ),
)
