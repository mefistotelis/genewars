/******************************************************************************/
// Free implementation of Bullfrog's GeneWars strategy game.
/******************************************************************************/
/** @file bioeng.cpp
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
#include "bioeng.hpp"

#include "bffile.h"
#include "data.hpp"

BioGame::BioGame()
    : players{0,0,0,0}, // for all items in array, call Player(0)
      planet(defaultPlanet),
      topoMorpher()
{
  // code at 0001:000612e4
  this->checksum = sizeof(BioGame);
}

BBOOL BioGame::Write(char *arg1, UBYTE arg2)
{
// code at 0001:0008a05c
}

BBOOL BioGame::ReadName(char *arg1, char *arg2)
{
  // code at 0001:0008a455
  TbFileHandle handle;
  ULONG checksum;

  handle = LbFileOpen(arg1, Lb_FILE_MODE_READ_ONLY);
  if ( handle != -1 )
  {
    LbFileRead(handle, &checksum, sizeof(checksum)); // not verified in this version
    LbFileRead(handle, arg2, sizeof(BioGame::saveName));
    LbFileClose(handle);
    return 1;
  }
  return 0;
}

BBOOL BioGame::Read(char *arg1, UBYTE arg2, SBYTE arg3, Player *arg4)
{
// code at 0001:0008a4bb
}

void BioGame::FreeAllAllocs()
{
// code at 0001:0008ae4c
}

void BioGame::RemoveTargetReferencesTo(Thing *arg1)
{
// code at 0001:0008af42
}

void BioGame::RegisterMapChangeWithThings()
{
// code at 0001:0008b2ac
}

void BioGame::ClearExplorationMapAndReshadeThings()
{
// code at 0001:0008b36e
}

void BioGame::CompareAllGames()
{
// code at 0001:0008b5af
}

void BioGame::Compare(BioGame &game1)
{
// code at 0001:0008b6df
}

void BioGame::ResetGameAndControl()
{
// code at 0001:0008b9b4
}

void BioGame::CheckForVictory()
{
// code at 0001:0008ba4a
}

/*char unsigned BioGame::__defarg()
{
// code at 0001:0000ba34
}*/

/*char unsigned BioGame::__defarg()
{
// code at 0001:0000ba14
}*/

/*char signed BioGame::__defarg()
{
// code at 0001:0000b9f4
}*/

/*Player * BioGame::__defarg()
{
// code at 0001:0000b9d0
}*/

void check_point_triangle( short *, short *, long, long, long, long, long, long, long, long )
{
// code at 0001:00049ce4
}

void mapxy_to_screenxy( long *, long *, short, short )
{
// code at 0001:00049df2
}

void base_mapxy_to_screenxy( long *, long *, short, short )
{
// code at 0001:0004a04a
}

void find_mapxy( short *, short *, long, long )
{
// code at 0001:0004a7cb
}

/******************************************************************************/
