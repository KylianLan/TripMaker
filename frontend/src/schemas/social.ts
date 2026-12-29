import { z } from 'zod'

export const friendRequestSchema = z.object({
  email: z.string().trim().min(1, 'Adresse e-mail requise.').email('Adresse e-mail invalide.'),
})

export const shareTripSchema = z.object({
  friend_user_id: z.number().int().positive(),
})
