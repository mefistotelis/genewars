/******************************************************************************/
// Free implementation of Bullfrog's GeneWars strategy game.
/******************************************************************************/
/** @file ifcoptions.cpp
 *     Implementation of related functions.
 * @par Purpose:
 *     Unknown.
 * @par Comment:
 *     None.
 * @author   Tomasz Lis
 * @date     12 Nov 2008 - 05 Nov 2021
 * @par  Copying and copyrights:
 *     This program is free software; you can redistribute it and/or modify
 *     it under the terms of the GNU General Public License as published by
 *     the Free Software Foundation; either version 2 of the License, or
 *     (at your option) any later version.
 */
/******************************************************************************/
#include "ifcoptions.hpp"

#include <cstdio>
#include <cstring>
#include "bfaudio.h"
#include "bfbox.h"
#include "bfdata.h"
#include "bffile.h"
#include "bfgentab.h"
#include "bfmusic.h"
#include "bfpalette.h"
#include "bfscreen.h"
#include "bfsound.h"
#include "cd.h"
#include "drawrng.h"
#include "mysprr.h"
#include "nldata.h"
#include "plysample.h"
#include "variable.h"
#include "data.hpp"
#include "game.hpp"
#include "misc.hpp"
#include "optimize.hpp"
#include "planet.hpp"

TbLoadFiles options_data[] = {
  { "data/filescr.anb",	(void **)&ifcOptions.anb, NULL, 0u, 0u, 0u },
  { "data/filescr.pal",	(void **)&ifcOptions.palette, NULL, 0u, 0u, 0u },
  { "", 				NULL, NULL, 0u, 0u, 0u }
};

IFCOptions::IFCOptions(MyGadget *gads)
    : IFCBase(), gad(gads)
{
  // code at 0001:0005e5bc, ignored internal flag to skip super ct
  this->mMs.delta = 1;
  this->canPause = 1;
}

void IFCOptions::PlugIn()
{
  // code at 0001:00018358
  if ( !snd.IsCDPlaying() )
    config.CDToSegment(CFI_DATA);

  // Remember where to go back to; there is no game to abandon if we came from the title
  this->previousIFC = IFCBase::pullOut;
  if ( this->previousIFC == &ifcTitle )
    ifcOptions_gads[8].flags |= 0x01;
  else
    ifcOptions_gads[8].flags &= ~0x01;

  currentIFC = this;
  this->paletteSetMode = IFCP_FADE;
  IFCBase::fullCopyToVRAM = 1;
  fullUpdate = 0;

  LbDataLoadAll(options_data);
  LbFileLoadAt("data/filescr.dat", b_screen);
  LbFileLoadAt("data/filescr.gla", ghost_table);
  this->spr = InitMyAnimBank(this->anb);
  this->sprites = this->anb->sprites;
  PrepMyGadgets(this->gad, this->sprites, this->spr);
  MyGadgets = this->gad;
  MyGDelay = 1;

  this->saveTextEntrySlot = -1;
  FindWhichSlotsAreUsed();

  font_info[1].PenColour = colour_lookup[1];
  font_info[1].OutlineColour = colour_lookup[0];
  if ( screenLock.NestLock() == Lb_SUCCESS )
  {
    memcpy(lbDisplay.WScreen, b_screen, 640 * 480);
    screenLock.NestUnlock();
  }
  if ( !mouseDebug )
    BlastScreens();

  // A single player game is paused for as long as the menu is open
  this->savePausedState = runFlags.Paused;
  if ( !runFlags.Network )
    runFlags.Paused = 1;
}

void IFCOptions::PullOut()
{
  // code at 0001:000184f4
  FreeMyGadgets(this->gad);
  LbDataFreeAll(options_data);

  if ( IFCBase::plugIn != &ifcPls )
  {
    if ( !config.IsCurrentDriveCDROM() )
      config.SetToCDROM();
  }
  else if ( !control.Flags.MusicOn )
  {
    snd.StopCD();
  }

  LbFileLoadAt("data/main.gla", ghost_table);
  LbPaletteFade(0, 0x10u, 1u);
  this->paletteSet = 0;
  currentIFC = NULL;
  config.SetToInstallDrive();
  config.sound.Write("sound.ini");
  runFlags.Paused = this->savePausedState;
}

void IFCOptions::Draw()
{
  // code at 0001:000185d1
  MyGadget *slots;
  MyGadget *slider;
  int i;
  long y;

  RefreshFromBScreenNormal();
  font_info[5].ControlFlags |= 0x20;

  slots = &ifcOptions_gads[6];
  SetTxtWindow(slots->x + 8, slots->y, slots->w - 16, slots->h);
  for ( i = 0, y = 0; i < 8; i++, y += 12 )
  {
    if ( this->slotUsed[i] )
      DrawFont(&font_info[5], 0, y, this->slotNames[i]);

    if ( this->selectedSlot == i )
    {
      // Animated markers, mirrored on both sides of the selected slot
      DrawMyFrameHR(slots->x + 2, slots->y + y + 6, &this->spr[4].first[this->mMs.current]);
      lbDisplay.DrawFlags |= Lb_SPRITE_FLIP_HORIZ;
      DrawMyFrameHR(slots->x + slots->w - 2, slots->y + y + 6, &this->spr[4].first[this->mMs.current]);
      lbDisplay.DrawFlags = 0;

      if ( this->saveTextEntrySlot == i )
      {
        // Blinking cursor after the name being typed
        if ( (control.Turn & 7) < 4 )
        {
          long textWidth;
          ULONG drawFlags;

          LbScreenSetGraphicsWindow(slots->x + 8, slots->y, slots->w - 16, slots->h);
          textWidth = FontStringWidth(&font_info[5], this->slotNames[this->saveTextEntrySlot]);
          drawFlags = lbDisplay.DrawFlags;
          lbDisplay.DrawFlags = 0;
          LbDrawBox(textWidth, y, font_info[5].SpaceSprite->SWidth, 12, 107);
          lbDisplay.DrawFlags = drawFlags;
          LbScreenSetGraphicsWindow(0, 0, lbDisplay.GraphicsScreenWidth, lbDisplay.GraphicsScreenHeight);
        }
        SetRefreshZones(slots->x, slots->y, slots->w, slots->h, 3);
      }
    }
  }
  UpdateMyMinSprite2(&this->spr[4], &this->mMs);
  SetTxtWindow(0, 0, lbDisplay.GraphicsScreenWidth, lbDisplay.GraphicsScreenHeight);

  if ( !control.Flags.MusicOn )
    DrawMyFrameHR(164, 98, this->spr[3].first);
  if ( !GetSoundActive() )
    DrawMyFrameHR(332, 98, this->spr[3].first);

  DrawFontCentered(&font_info[5], 226, 107, strings[275]);
  DrawFontCentered(&font_info[5], 395, 107, strings[276]);
  DrawFontCentered(&font_info[5], 160, 249, strings[277]);
  DrawFontCentered(&font_info[5], 460, 249, strings[278]);
  DrawFontCentered(&font_info[5], 253, 361, strings[279]);
  DrawFontCentered(&font_info[5], 361, 361, strings[280]);
  DrawFontCentered(&font_info[5], 311, 178, strings[282]);

  slider = &ifcOptions_gads[0];
  DrawRangeHSprite(slider->x, slider->y, slider->w, slider->h, GetCDVolume(), 127, &this->sprites[1], NULL);
  SetRefreshZones(slider->x, slider->y, slider->w, slider->h, 3);
  slider = &ifcOptions_gads[1];
  DrawRangeHSprite(slider->x, slider->y, slider->w, slider->h, GetCurrentSoundMasterVolume(), 127, &this->sprites[1], NULL);
  SetRefreshZones(slider->x, slider->y, slider->w, slider->h, 3);

  LbScreenSetGraphicsWindow(0, 0, lbDisplay.GraphicsScreenWidth, lbDisplay.GraphicsScreenHeight);
  helper.SetColors(96, 80, 77, 70);
  DrawAllMyGadgets();
}

void IFCOptions::Update()
{
  // code at 0001:00018a29
  long pos;

  IFCBase::gadID = CheckMyGadgetsOnly();

  // While a save name is being typed, the buttons do nothing
  if ( this->saveTextEntrySlot > -1 )
  {
    if ( textEntry.PressedReturn() )
    {
      if ( this->slotNames[this->saveTextEntrySlot][0] != '\0' )
      {
        strcpy(bio.saveName, this->slotNames[this->saveTextEntrySlot]);
      }
      else
      {
        sprintf(bio.saveName, "Save %d", this->saveTextEntrySlot + 1);
        strcpy(this->slotNames[this->saveTextEntrySlot], bio.saveName);
      }
      sprintf((char *)scratch, "save/save%d.sav", this->saveTextEntrySlot);
      bio.Write(config.InsertInstallDir((char *)scratch));
      this->saveTextEntrySlot = -1;
    }
    else if ( textEntry.PressedEscape() )
    {
      this->saveTextEntrySlot = -1;
    }
    return;
  }

  switch ( IFCBase::gadID )
  {
  case OPTIONS_SAVE:
    // Only starts the name entry; the file is written when Return is pressed
    if ( control.Flags.GameStart )
    {
      this->slotUsed[this->selectedSlot] = 1;
      textEntry.SetupText(this->slotNames[this->selectedSlot], 15, 0);
      this->saveTextEntrySlot = this->selectedSlot;
    }
    break;
  case OPTIONS_LOAD:
    if ( this->slotUsed[this->selectedSlot] )
    {
      sprintf((char *)scratch, "save/save%d.sav", this->selectedSlot);
      StopMusic();
      StopAllSamples();
      bio.Read(config.InsertInstallDir((char *)scratch), 0);
      config.CDToSegment(CFI_SOUNDS);
      LoadSounds(0);
      control.Flags.Conquest = 1;
      NewInterface(ifcPls);
      if ( screenLock.NestLock() == Lb_SUCCESS )
      {
        GenerateBlockTable();
        screenLock.NestUnlock();
      }
      ifcPls.ResetForNewGame();
    }
    break;
  case OPTIONS_SLOTS:
    snd.Sound(localPlayer, S_BUTTON2);
    this->selectedSlot = (MyGY - ifcOptions_gads[6].y) / 12;
    break;
  case OPTIONS_QUIT_TO_DOS:
    snd.Sound(localPlayer, S_POPGUN);
    control.Flags.QuitGame = 1;
    break;
  case OPTIONS_ABANDON:
    snd.Sound(localPlayer, S_BUTTON4);
    if ( control.Flags.GameStart )
      NewInterface(ifcLoseLevel);
    else
      NewInterface(ifcTitle);
    break;
  case OPTIONS_RESUME:
    snd.Sound(localPlayer, S_BUTTON4);
    NewInterface(*this->previousIFC);
    break;
  case OPTIONS_MUSIC_TOGGLE:
    snd.Sound(localPlayer, S_BUTTON1);
    control.Flags.MusicOn ^= 1;
    break;
  case OPTIONS_SFX_TOGGLE:
    snd.Sound(localPlayer, S_BUTTON1);
    if ( GetSoundActive() )
      SwitchOffSound();
    else
      SwitchOnSound();
    break;
  case OPTIONS_MUSIC_SLIDER:
    pos = lbDisplay.MMouseX - 169;
    if ( pos < 0 )
      pos = 0;
    SetCDVolume(127 * pos / 116);
    break;
  case OPTIONS_SFX_SLIDER:
    SetSoundMasterVolume(127 * (lbDisplay.MMouseX - 338) / 116);
    break;
  }
}

void IFCOptions::FindWhichSlotsAreUsed()
{
  // code at 0001:00018fb2
  int i;

  for ( i = 0; i < 8; i++ )
  {
    sprintf((char *)scratch, "save/save%d.sav", i);
    this->slotUsed[i] = bio.ReadName(config.InsertInstallDir((char *)scratch), this->slotNames[i]);
  }
}


/******************************************************************************/
