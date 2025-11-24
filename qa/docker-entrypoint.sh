#!/bin/bash
# Entrypoint script to handle Docker socket permissions
# This script runs as root to fix permissions, then switches to qauser

# Get the docker group ID from the mounted socket
if [ -e /var/run/docker.sock ]; then
    DOCKER_GID=$(stat -c "%g" /var/run/docker.sock 2>/dev/null || stat -f "%g" /var/run/docker.sock 2>/dev/null || echo "")
    
    if [ -n "$DOCKER_GID" ]; then
        # If socket is owned by root (GID 0), we need to handle it differently
        if [ "$DOCKER_GID" = "0" ]; then
            # Socket is owned by root - add qauser to root group or change socket group
            # For Docker-in-Docker, we'll add qauser to root group temporarily
            usermod -aG root qauser 2>/dev/null || true
            # Also ensure docker group exists and add user to it
            groupadd -f docker 2>/dev/null || true
            usermod -aG docker qauser 2>/dev/null || true
        else
            # Socket has a specific group - match it
            # Remove existing docker group if it has wrong GID
            if getent group docker > /dev/null 2>&1; then
                EXISTING_GID=$(getent group docker | cut -d: -f3)
                if [ "$EXISTING_GID" != "$DOCKER_GID" ]; then
                    groupdel docker 2>/dev/null || true
                fi
            fi
            # Create docker group with correct GID
            if ! getent group "$DOCKER_GID" > /dev/null 2>&1; then
                groupadd -g "$DOCKER_GID" docker 2>/dev/null || true
            fi
            # Add user to docker group
            usermod -aG "$DOCKER_GID" qauser 2>/dev/null || true
        fi
    fi
fi

# Switch to qauser and execute the original command
exec gosu qauser "$@"

