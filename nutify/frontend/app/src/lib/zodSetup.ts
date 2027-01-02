/** Imported before anything else: schemas read this setting when they are created. */

import { config } from 'zod'

// The content security policy forbids code built from text.
config({ jitless: true })
