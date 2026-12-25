/**
 * Command Presentation Helpers.
 *
 * Maps UPS command names to human-friendly metadata and icons.
 */

import { COMMAND_DETAILS, COMMAND_ICONS, type CommandDetail } from './commandCatalog'

function fallbackDetails(commandName: string, description: string): CommandDetail {
  return {
    title: commandName,
    description: description && description !== commandName ? description : 'UPS command',
    warning: 'Be careful in executing this command.',
  }
}

export function detailsForCommand(commandName: string, description = ''): CommandDetail {
  return COMMAND_DETAILS[commandName] ?? fallbackDetails(commandName, description)
}

export function iconForCommand(commandName: string): string {
  return COMMAND_ICONS[commandName] ?? 'fa-terminal'
}

/** Commands for which NUT accepts an optional delay in seconds. */
export function acceptsDelay(commandName: string): boolean {
  return commandName.endsWith('.delay') || (commandName.startsWith('shutdown.') && commandName !== 'shutdown.stop')
}
