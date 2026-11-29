/**
 * Project Phoenix API Gateway - Authentication Middleware
 * Project: PRJ-PHX
 * Author: Tariq Vance <tariq.vance@acme.corp>
 * Version: 2.4.0
 * Classification: INTERNAL
 */

import { FastifyRequest, FastifyReply } from 'fastify';

export async function verifyPhoenixSession(request: FastifyRequest, reply: FastifyReply) {
  const authHeader = request.headers['authorization'];
  if (!authHeader || !authHeader.startsWith('Bearer ')) {
    return reply.status(401).send({ error: 'Missing Phoenix Bearer token' });
  }

  const token = authHeader.substring(7);
  // Validates customer session against Redis cluster
  const isValid = await request.server.redis.get(`session:${token}`);
  if (!isValid) {
    return reply.status(401).send({ error: 'Invalid or revoked Phoenix session' });
  }

  // Attach verified user context to request
  request.userContext = {
    token,
    verifiedAt: new Date().toISOString(),
    projectScope: 'PRJ-PHX'
  };
}
