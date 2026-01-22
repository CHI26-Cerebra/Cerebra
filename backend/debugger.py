import logging
from typeguard import typechecked
from pathlib import Path
from sqlglot.expressions import Expression

class CustomFormatter(logging.Formatter):
    grey = "\x1b[38;20m"
    yellow = "\x1b[33;20m"
    red = "\x1b[31;20m"
    bold_red = "\x1b[31;1m"
    reset = "\x1b[0m"
    # str_format = "%(asctime)s - %(name)s - %(levelname)s - %(message)s (%(filename)s:%(lineno)d)"
    str_format = "[%(filename)s:%(lineno)d] %(levelname)s: %(message)s "

    FORMATS = {
        logging.DEBUG: grey + str_format + reset,
        logging.INFO: grey + str_format + reset,
        logging.WARNING: yellow + str_format + reset,
        logging.ERROR: red + str_format + reset,
        logging.CRITICAL: bold_red + str_format + reset
    }

    @typechecked
    def format(self, record):
        log_fmt = self.FORMATS.get(record.levelno)
        formatter = logging.Formatter(log_fmt)
        return formatter.format(record)
  
@typechecked
def initLogger():
    logger = logging.getLogger("My_app")
    logger.setLevel(logging.DEBUG)

    # create console handler with a higher log level
    ch = logging.StreamHandler()
    ch.setLevel(logging.DEBUG)

    ch.setFormatter(CustomFormatter())

    logger.addHandler(ch)
    return logger

@typechecked
def astNodeNotFound(nodetype: str) -> str:
    return "ASTNodeNotFound: " + nodetype + "."

def unsupportExp(exptype: str) -> str:
    return "Unsupport Expression: " + exptype + "."

@typechecked
def tryGetASTNode(ast: Expression, astName: str):
    astNode = ast.args.get(astName)
    if astNode == None:
        notFound = astNodeNotFound(astName)
        astContent = ast.__repr__()
        astSQL = ast.sql(dialect="sqlite", pretty=True)
        debugger.warning(notFound + "\nAST:" + astContent + "\nSQL:" + astSQL)
        raise RuntimeError(notFound)
    return astNode

@typechecked
def tryGetThis(ast: Expression):
    astThis = ast.this
    if astThis == None:
        debugger.warning(astNodeNotFound("this"))
        raise RuntimeError()
    return astThis

@typechecked
def tryGetExpressions(ast: Expression):
    astExpressions1 = ast.args['expressions'][0]
    astExpressions2 = ast.args['expressions'][1]
    astExpressions3 = ast.args['expressions'][2]

    if astExpressions1 == None or astExpressions2 == None or astExpressions3 == None:
        debugger.warning(astNodeNotFound("expressions"))
        raise RuntimeError()
    return astExpressions1, astExpressions2, astExpressions3

@typechecked
def tryGetExpressions2(ast: Expression):
    astExpressions1 = ast.args['expressions'][0]
    astExpressions2 = ast.args['expressions'][1]

    if astExpressions1 == None or astExpressions2 == None:
        debugger.warning(astNodeNotFound("expressions"))
        raise RuntimeError()
    return astExpressions1, astExpressions2

def initDebugFile(debug_folder_path: str):
    Path(debug_folder_path).mkdir(parents=True, exist_ok=True)
    debug_file = Path(debug_folder_path) / "prompt&Resp.txt"
    if not debug_file.exists():
        with open(debug_file, 'w', encoding='utf-8') as f:
            f.write("")
            f.close()

@typechecked
def debugInfo2File(debug_info: str, file_path: Path, on: bool = True):
    if on:
        file_path.parent.mkdir(parents=True, exist_ok=True)
        with open(file_path, 'a', encoding='utf-8') as f:
            f.write(debug_info)

debugger = initLogger()