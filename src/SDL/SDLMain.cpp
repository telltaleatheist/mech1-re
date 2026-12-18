#define SDL_MAIN_HANDLED
#include <rekit/disc_images.h>
#include <rekit/family.h>
#include "SDLBackend.h"
#include <SDL3/SDL_main.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "mechwarrior/combat_pose.h"
#include "mechwarrior/combat_cockpit.h"
#include "mechwarrior/combat_startup.h"
#include "mechwarrior/combat_import.h"
#include "SDLNotice.h"
#include "SDLSetup.h"
#include "mechwarrior/problem.h"
#include <string>
static FILE *diagnosticAudio;
static uint64_t nextDiagnosticFrame;
static void RecordDiagnosticAudio(const float *samples,uint32_t count)
{
    if (fwrite(samples,sizeof(float),count,diagnosticAudio)!=count)
        MwSdlFail("Write private diagnostic audio");
}
static void TraceDiagnosticFrame(void)
{
    uint64_t now=SDL_GetTicks();
    if (!mwSdlCombatActive || now<nextDiagnosticFrame || !combatWorld.playerUnitBinding
        || !combatWorld.playerUnitBinding->positionedLeftLeg) return;
    nextDiagnosticFrame=now+1000;
    const BtechPooledWorldObject *body=combatWorld.playerUnitBinding->positionedLeftLeg;
    fprintf(stderr,"Combat time=%llu tick=%u position=%ld,%ld step=%d pose=%u/%u gait=%u sound=%u timerLagMs=%.2f audioQueueMs=%u tickMs=%.1f speed=%u lateAudioFrames=%llu underrunFrames=%llu\n",
        (unsigned long long)now,combatStartup.combatTickCounter,
        (long)(int32_t)body->object.prefix.position.positionA,
        (long)(int32_t)body->object.prefix.position.positionB,
        body->forwardStepScale,combatPose.playerPoseSequence,combatPose.playerPoseFrame,
        combatPose.playerPoseDistanceAccumulator,combatImport.combatSoundEnabled,
        MwSdlTimerLagMilliseconds(),MwSdlQueuedAudioMilliseconds(),
        (double)MwSdlCombatTickNanoseconds()/1e6,(unsigned)mwSdlCombatSpeed,(unsigned long long)MwSdlLateAudioFrames(),
        (unsigned long long)MwSdlAudioUnderrunFrames());
    for (uint16_t slot=1;slot<COMBAT_MECH_SLOTS;++slot)
    {
        const BtechPooledWorldObject *other=combatMechs.unitBindings[slot].positionedLeftLeg;
        if (!combatMechs.unitBindings[slot].mech || !other) continue;
        fprintf(stderr,"AI slot=%u position=%ld,%ld step=%d\n",slot,
            (long)(int32_t)other->object.prefix.position.positionA,
            (long)(int32_t)other->object.prefix.position.positionB,
            other->forwardStepScale);
    }
    fflush(stderr);
}
static bool JoinWriteDirectory(const char *name,char *path,size_t size)
{
    char directory[4096];
    if (!MwSdlResolveWriteDirectory(directory,sizeof(directory))) return false;
    size_t length=strlen(directory);
    const char *separator=length && (directory[length-1]=='/' || directory[length-1]=='\\')?"":"/";
    return snprintf(path,size,"%s%s%s",directory,separator,name)<(int)size;
}
/* Why the last step failed: the problem noted, else SDL's words. */
static std::string Because(void)
{
    const char *problem=MwLastProblem();
    if (!*problem) problem=SDL_GetError();
    return problem && *problem?problem:"the log says why.";
}
static int Refuse(int code,const std::string &why) {MwSdlRefuseStart(why);return code;}
int main(int argc,char **argv)
{
    rekit::use_family(rekit::kBattleTechFamily);
    rekit::register_disc_images();
    const int startArgc=argc; /* the start's own words, before --data and the pilot's are taken out */
    MwSdlPrepareNotices(!MwSetupUnattended() && !MwSdlScriptedRun());
    /* A run with no player (a test's, a hidden one) is a background app on
     * macOS: SDL then never makes it a foreground app or activates it, so it
     * can't take the keyboard from whoever is at the machine. It comes before
     * every SDL_Init, the setup screen's too. */
    if (MwSetupUnattended()) SDL_SetHint(SDL_HINT_MAC_BACKGROUND_APP,"1");
    const char *pilotDirectory=NULL;
    bool badData=false;
    /* --data DIR, anywhere: where our data/ folder is. */
    for (int index=1;index<argc;++index)
    {
        if (strcmp(argv[index],"--data")) continue;
        if (index+1>=argc || !MwSdlSetDataDirectory(argv[index+1])) {badData=true;break;}
        for (int rest=index;rest+2<=argc;++rest) argv[rest]=argv[rest+2];
        argc-=2;break;
    }
    /* The launcher's asks about the setup, answered on stdout alone, before anything else of a start. */
    if (argc>=3 && !strcmp(argv[1],"--setup") && MwSetupServedAsk(argc-2,argv+2))
    {
        MwSdlPrepareNotices(false);
        return MwSetupServe(argc-2,argv+2);
    }
    if(argc>=3 && !strcmp(argv[argc-2],"--support-pilot"))
    {pilotDirectory=argv[argc-1];argc-=2;}
    else if(argc>=2 && !strcmp(argv[argc-1],"--no-support-pilot"))--argc;
    bool help=argc==2 && (!strcmp(argv[1],"--help") || !strcmp(argv[1],"-h"));
    /* The launcher contract (re-kit): --status answers before anything
     * is read or written; --setup sets the game up and plays nothing. */
    if (argc==2 && !strcmp(argv[1],"--status")) return MwSetupPrintStatus();
    bool setupOnly=argc==2 && !strcmp(argv[1],"--setup");
    /* The menu's CHANGE (SDLMenu.cpp): the setup, then the game, with the new
     * files when it is done, else with the ones it had (the folder after it). */
    bool thenPlay=(argc==3 || argc==4) && !strcmp(argv[1],"--setup") && !strcmp(argv[2],"--then-play");
    const char *formerFolder=thenPlay && argc==4?argv[3]:NULL;
    bool setupWords=argc>2 && !strcmp(argv[1],"--setup") && !thenPlay; /* Words it doesn't know: no game folder of that name is meant. */
    /* Any other word with a dash is an option it doesn't know (a folder of such a name is given as ./-name). */
    const char *unknown=NULL;
    for (int index=1;index<argc && !unknown && !help && !setupOnly && !thenPlay && !setupWords && !badData;++index)
        if (argv[index][0]=='-' && argv[index][1]) unknown=argv[index];
    bool installed=argc==1 || setupOnly || thenPlay;
    if (help || setupOnly || setupWords) MwSdlPrepareNotices(false); /* Their answer is what they print. */
    /* A Mac app run from directly in an Applications folder: moved into its game folder and started again there. Only
     * a player's plain start (MwSetupMovesLooseApp). */
    if (MwSetupMovesLooseApp(startArgc,MwSetupUnattended(),MwSdlScriptedRun()) && MwSetupMoveLooseMacApp()) return 0;
    if (!help && !setupWords && !unknown) MwSetupSettleUserFolder();
    /* Not for a start that is refused its arguments: too many, or an unknown option. */
    if (!help && !unknown && (thenPlay || (argc<=3 && (argc==1 || argv[1][0]!='-')))) MwSetupRecordProgram();
    if (!help && !setupOnly && !setupWords && !unknown)
    {
        /* No console when double-clicked: the log goes beside the saves. */
        char logPath[4200];
        if (JoinWriteDirectory("mechwarrior.log",logPath,sizeof(logPath))) MwSdlOpenLog(logPath,argc==1 || thenPlay);
    }
    if (badData) return Refuse(2,"--data needs a folder.");
    if (help || setupWords || unknown || (argc>3 && !thenPlay))
    {const char *name="mw1r";  /* the shipped program's name (an AppImage starts it as AppRun) */
    fprintf(help?stdout:stderr,"Usage: %s [<game folder> [existing capture directory]] [--support-pilot DIRECTORY | --no-support-pilot] [--data DIRECTORY]\n"
        "       %s --status | --setup | --setup --then-play [<game folder before>]\n"
        "       %s --setup --describe | --search | --look PICK | --install PICK [--folder DIRECTORY] | --shared [--folder DIRECTORY]\n"
        "Without a game folder: the one remembered in the player's MechWarrior.ini or the player's own copy, else the\n"
        "setup (pick your copy, its folder or the archive it came in: it is copied beside the saves); the log and F12\n"
        "captures then go beside the saves. --status prints what is found as JSON; --setup only sets the game up, with more words as the launcher asks it;\n"
        "--setup --then-play sets it up and plays, with the folder before if the setup is cancelled or fails.\n"
        "EGA; music= in MechWarrior.ini; arrows and Enter; Ctrl+Escape quits; F12 captures; F11 stops Support pilot;\n"
        "- and + change the combat speed; Shift+Alt+F1 (Cmd+Shift+F1 on a Mac) opens the setup menu over the game.\n",name,name,name);
    if (unknown) return Refuse(2,std::string("It was started with an option it doesn't know: ")+unknown+". --help lists what it knows.");
    return help?0:Refuse(2,"It was started with more arguments than it knows.");}
    SDL_SetMainReady();
    if(!MwSdlConfigureSupportPilot(pilotDirectory))
        return Refuse(2,"Cannot open Support pilot directory.");
    const char *timingPath=getenv("MECHWARRIOR_TIMING_CONFIG");
    bool optionalTiming=timingPath==NULL;
    char defaultTimingPath[4096];
    if (!timingPath)
    {
        const char *base=SDL_GetBasePath();
        if (!base || snprintf(defaultTimingPath,sizeof(defaultTimingPath),"%sMechWarrior.ini",base)>=(int)sizeof(defaultTimingPath))
            return Refuse(2,"The program's own folder can't be read.");
        timingPath=defaultTimingPath;
    }
    if (!MwSdlLoadTimingConfiguration(timingPath,optionalTiming))
        return Refuse(2,std::string("Invalid MechWarrior configuration: ")+timingPath+" (combat tick, speed or music).");
    if (!MwSdlLoadUserConfiguration())
        return Refuse(2,"Invalid player configuration: MechWarrior.ini in the save directory (combat tick, speed or music).");
    printf("Combat tick: %u ms at 1x, speed %ux (- and + in combat); PIT/audio keep hardware rate.\n",
        mwSdlCombatTickMs,(unsigned)mwSdlCombatSpeed);
    fflush(stdout); /* Keep startup information live when the launcher logs it. */
    MwSdlSetMenuRecipe(MwSetupMenuRecipe()); /* the kit's menu over the game, started with it */
    char installedFolder[4096],captures[4200];
    if (installed)
    {
        /* F12 captures go beside the saves too. */
        if (!MwSdlResolveWriteDirectory(captures,sizeof(captures))) return Refuse(1,"The folder for saves can't be made: "+Because());
        int ready=MwSetupResolveGame(thenPlay?MW_SETUP_THEN_PLAY:setupOnly?MW_SETUP_ONLY:MW_SETUP_PLAY,
            installedFolder,sizeof(installedFolder));
        if (thenPlay && ready)
        {
            /* Not set up again: the game goes on with the files it had. */
            printf("setup: %s; the game starts with the files it had\n",ready==1?"cancelled":"failed");
            if (formerFolder && strlen(formerFolder)<sizeof(installedFolder))
            {
                strcpy(installedFolder,formerFolder);ready=0;
                printf("setup: game files %s\n",installedFolder);
            }
            else ready=MwSetupResolveGame(MW_SETUP_PLAY,installedFolder,sizeof(installedFolder));
            fflush(stdout);
        }
        if (setupOnly || ready)
        {
            /* The setup has printed why; 1 is the player's own cancel. */
            const std::string why=Because();
            SDL_Quit();
            if (setupOnly || ready==1) return setupOnly?ready:0;
            return Refuse(1,"The setup failed: "+why);
        }
        /* The original's own saves in that copy, brought into the player's folder once (docs/upgrade-audit.md). */
        MwSetupImportDosSaves(installedFolder);
        if (!MwSdlInitialize(installedFolder,captures))
        {
            const std::string why="MechWarrior could not start from "+std::string(installedFolder)+": "+Because();
            SDL_Quit();return Refuse(1,why);
        }
    }
    else if (!MwSdlInitialize(argv[1],argc==3?argv[2]:"."))
        return Refuse(1,"Cannot initialize the private installation/SDL: "+Because());
    if (getenv("MECHWARRIOR_DIAGNOSTICS") && argc==3)
    {
        char audioPath[4096];
        if (snprintf(audioPath,sizeof(audioPath),"%s/speaker.f32",argv[2])>=(int)sizeof(audioPath)) return 2;
        diagnosticAudio=fopen(audioPath,"wbx");
        if (!diagnosticAudio) return 2;
        mwSdlAudioObserver=RecordDiagnosticAudio;mwSdlFrameObserver=TraceDiagnosticFrame;
    }
    int result=MwSdlRunCampaign();
    mwSdlAudioObserver=NULL;mwSdlFrameObserver=NULL;
    if (diagnosticAudio) {fclose(diagnosticAudio);diagnosticAudio=NULL;}
    MwSdlShutdown();return result;
}
