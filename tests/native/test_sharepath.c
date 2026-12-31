/* test_sharepath.c - TRUE-SOURCE test of agent/shared/sharepath.h (agent
 * 1.107.0): the fleet folder moved from <share>\Utility\Retro Automation to
 * <share>\Files\Utility\Retro Automation. Boxes set up with install_agent.bat
 * hold the OLD path in the registry, so changing only the compiled default
 * (the buggy form) leaves them on it, cut off once the old folder goes. */
#include "munit.h"
#include <string.h>
#include "../../agent/shared/sharepath.h"

static char out[512];
#define MOVES(in, want) do { CHECK(ra_share_path_moved(in, out, sizeof(out)) == 1, "moved: " in); \
                             CHECK(strcmp(out, want) == 0, "wrong new path for: " in); } while (0)
#define STAYS(in) CHECK(ra_share_path_moved(in, out, sizeof(out)) == 0, "must be left alone: " in)

TEST(the_default_is_the_new_folder)
{
    CHECK(strcmp(RA_SHARE_DIR, "\\\\192.168.1.122\\files\\Files\\Utility\\Retro Automation") == 0, "default folder");
    CHECK(strcmp(RA_SHARE_DIR, RA_SHARE_DIR_OLD) != 0, "old and new must differ");
}

TEST(an_old_stored_path_is_moved)
{
    MOVES(RA_SHARE_DIR_OLD "\\retro_agent.exe", RA_SHARE_DIR "\\retro_agent.exe");
    MOVES(RA_SHARE_DIR_OLD, RA_SHARE_DIR);
    MOVES("Z:\\Utility\\Retro Automation\\retro_chat.exe",
          "Z:\\Files\\Utility\\Retro Automation\\retro_chat.exe");
    /* SMB paths are case-insensitive, and the rest of the text is kept */
    MOVES("\\\\192.168.1.122\\FILES\\utility\\retro automation\\X.exe",
          "\\\\192.168.1.122\\FILES\\Files\\utility\\retro automation\\X.exe");
}

TEST(anything_else_is_left_alone)
{
    STAYS("");
    STAYS(RA_SHARE_DIR "\\retro_agent.exe");              /* already moved */
    STAYS("Z:\\Files\\Utility\\Retro Automation\\a.exe");
    STAYS("\\\\10.0.0.5\\files\\Utility\\Retro Automation\\retro_agent.exe");
    STAYS(RA_SHARE_DIR_OLD " 2\\retro_agent.exe");
    STAYS("C:\\RETRO_AGENT\\retro_agent.exe");
    STAYS("\\\\192.168.1.122\\files\\Utility\\Drivers");
}

TEST(a_path_that_does_not_fit_is_not_truncated)
{
    char small[60];
    CHECK(ra_share_path_moved(RA_SHARE_DIR_OLD "\\retro_agent.exe", small, sizeof(small)) == 0,
          "too long for the buffer: refuse, do not cut");
}

MUNIT_MAIN("the fleet folder's move on the share (agent/shared/sharepath.h)",
    RUN(the_default_is_the_new_folder);
    RUN(an_old_stored_path_is_moved);
    RUN(anything_else_is_left_alone);
    RUN(a_path_that_does_not_fit_is_not_truncated);
)
