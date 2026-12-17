import { endSession, redirect } from '../../lib/session.js';

export const GET = () => redirect('/', [['Set-Cookie', endSession()]]);
