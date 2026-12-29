import { z } from 'zod'

export const loginSchema = z.object({
  email: z.string().trim().min(1, 'Adresse e-mail requise.').email('Adresse e-mail invalide.'),
  password: z.string().min(1, 'Mot de passe requis.'),
})

export const registerSchema = z.object({
  name: z
    .string()
    .trim()
    .min(2, 'Le nom doit contenir au moins 2 caractères.')
    .max(100, 'Le nom ne doit pas dépasser 100 caractères.'),
  email: z.string().trim().min(1, 'Adresse e-mail requise.').email('Adresse e-mail invalide.'),
  password: z
    .string()
    .min(8, 'Le mot de passe doit contenir au moins 8 caractères.')
    .max(128, 'Mot de passe trop long.'),
  default_car_capacity: z.coerce
    .number()
    .int()
    .min(1, 'Minimum 1 place.')
    .max(9, 'Maximum 9 places.'),
})

export const verifyEmailSchema = z.object({
  token: z.string().trim().min(6, 'Jeton de validation invalide.'),
})

export const profileSchema = z.object({
  name: z
    .string()
    .trim()
    .min(2, 'Le nom doit contenir au moins 2 caractères.')
    .max(100, 'Le nom ne doit pas dépasser 100 caractères.'),
  default_car_capacity: z.coerce
    .number()
    .int()
    .min(1, 'Minimum 1 place.')
    .max(9, 'Maximum 9 places.'),
})
