"""Docker-based test runner for repository validation."""

import os
import json
import tempfile
import subprocess
import shutil
import time
import re
import structlog
from typing import List, Dict, Any, Optional
from pathlib import Path

logger = structlog.get_logger()


class DockerTestRunner:
    """Run tests in isolated Docker containers."""
    
    def __init__(self):
        """Initialize Docker client - using subprocess for reliability."""
        import os
        socket_path = "/var/run/docker.sock"
        
        # Verify Docker CLI is available (more reliable than Python library)
        try:
            result = subprocess.run(
                ["docker", "version", "--format", "{{.Server.Version}}"],
                capture_output=True,
                text=True,
                timeout=5,
                env={**os.environ, "DOCKER_HOST": ""}  # Ensure clean environment
            )
            if result.returncode == 0:
                docker_version = result.stdout.strip()
                logger.info(f"Docker CLI accessible, version: {docker_version}")
            else:
                raise RuntimeError(f"Docker CLI failed: {result.stderr}")
        except FileNotFoundError:
            raise RuntimeError("Docker CLI not found in PATH")
        except Exception as e:
            raise RuntimeError(f"Docker CLI check failed: {e}")
        
        # Verify socket exists
        if not os.path.exists(socket_path):
            raise RuntimeError(f"Docker socket not found at {socket_path}")
        
        # Store socket path for subprocess-based operations
        self.socket_path = socket_path
        self.use_subprocess = True  # Use subprocess instead of Python library
        
        logger.info("Docker test runner initialized (using subprocess-based Docker commands)")
    
    def run_tests(
        self,
        repository_url: str,
        commit_hash: str,
        file_changes: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Run tests for a repository at a specific commit."""
        logger.info(
            "Starting test execution",
            repo=repository_url,
            commit=commit_hash,
            changes=len(file_changes)
        )
        
        temp_dir = None
        start_time = time.time()
        
        try:
            # 1. Clone repository to temporary directory
            temp_dir = tempfile.mkdtemp(prefix="test_runner_")
            logger.info("Cloning repository", temp_dir=temp_dir)
            
            repo_dir = self._clone_repository(repository_url, temp_dir)
            
            # 2. Checkout specific commit
            self._checkout_commit(repo_dir, commit_hash)
            
            # 3. Apply file changes
            self._apply_file_changes(repo_dir, file_changes)
            
            # 4. Detect language and test framework
            language = self._detect_language(file_changes, repo_dir)
            test_command = self._detect_test_command(repo_dir, language)
            
            if not test_command:
                logger.warning("Could not detect test command, skipping test execution")
                return {
                    "passed": False,
                    "total": 0,
                    "failed": 0,
                    "execution_time_ms": int((time.time() - start_time) * 1000),
                    "error": "Could not detect test command. Ensure test framework is configured."
                }
            
            # 5. Run tests in Docker container
            image = self._get_test_image(language)
            result = self._run_container_tests(image, repo_dir, test_command, language)
            
            # 6. Parse test results
            test_results = self._parse_test_results(result, language)
            test_results["execution_time_ms"] = int((time.time() - start_time) * 1000)
            
            logger.info("Test execution completed", results=test_results)
            return test_results
            
        except Exception as e:
            logger.error("Test execution failed", error=str(e), exc_info=e)
            return {
                "passed": False,
                "total": 0,
                "failed": 0,
                "execution_time_ms": int((time.time() - start_time) * 1000) if start_time else 0,
                "error": str(e)
            }
        finally:
            # Cleanup temporary directory
            if temp_dir and os.path.exists(temp_dir):
                try:
                    shutil.rmtree(temp_dir)
                    logger.info("Cleaned up temporary directory", temp_dir=temp_dir)
                except Exception as e:
                    logger.warning("Failed to cleanup temp directory", error=str(e))
    
    def _clone_repository(self, repository_url: str, temp_dir: str) -> str:
        """Clone repository to temporary directory."""
        try:
            repo_name = repository_url.split("/")[-1].replace(".git", "")
            repo_dir = os.path.join(temp_dir, repo_name)
            
            # Clone repository
            subprocess.run(
                ["git", "clone", "--depth", "50", repository_url, repo_dir],
                check=True,
                capture_output=True,
                timeout=120
            )
            
            logger.info("Repository cloned successfully", repo_dir=repo_dir)
            return repo_dir
        except subprocess.CalledProcessError as e:
            logger.error("Failed to clone repository", error=e.stderr.decode() if e.stderr else str(e))
            raise RuntimeError(f"Failed to clone repository: {e}")
        except subprocess.TimeoutExpired:
            raise RuntimeError("Repository clone timed out")
    
    def _checkout_commit(self, repo_dir: str, commit_hash: str) -> None:
        """Checkout specific commit in repository."""
        try:
            subprocess.run(
                ["git", "checkout", commit_hash],
                cwd=repo_dir,
                check=True,
                capture_output=True,
                timeout=30
            )
            logger.info("Checked out commit", commit=commit_hash)
        except subprocess.CalledProcessError as e:
            # Try fetching more history if commit not found
            try:
                subprocess.run(
                    ["git", "fetch", "--unshallow"],
                    cwd=repo_dir,
                    check=False,
                    capture_output=True,
                    timeout=60
                )
                subprocess.run(
                    ["git", "checkout", commit_hash],
                    cwd=repo_dir,
                    check=True,
                    capture_output=True,
                    timeout=30
                )
                logger.info("Checked out commit after fetch", commit=commit_hash)
            except subprocess.CalledProcessError:
                logger.error("Failed to checkout commit", commit=commit_hash, error=e.stderr.decode() if e.stderr else str(e))
                raise RuntimeError(f"Failed to checkout commit {commit_hash}")
    
    def _apply_file_changes(self, repo_dir: str, file_changes: List[Dict[str, Any]]) -> None:
        """Apply file changes from the trace to the repository."""
        for change in file_changes:
            file_path = change.get("path", "")
            diff = change.get("diff")
            
            if not file_path:
                continue
            
            # Remove leading slash if present
            file_path = file_path.lstrip("/")
            full_path = os.path.join(repo_dir, file_path)
            
            # Create directory if needed
            os.makedirs(os.path.dirname(full_path), exist_ok=True)
            
            if diff:
                # Apply diff if available
                try:
                    # Write diff to temporary file
                    diff_file = os.path.join(repo_dir, ".patch.tmp")
                    with open(diff_file, "w") as f:
                        f.write(diff)
                    
                    # Apply patch
                    subprocess.run(
                        ["git", "apply", diff_file],
                        cwd=repo_dir,
                        check=False,
                        capture_output=True
                    )
                    
                    os.remove(diff_file)
                    logger.info("Applied diff to file", file=file_path)
                except Exception as e:
                    logger.warning("Failed to apply diff, will try direct file write", file=file_path, error=str(e))
            
            # If no diff or diff failed, we can't apply changes without the full file content
            # This is a limitation - ideally we'd have the full new file content
            if not diff:
                logger.warning("No diff available for file, skipping", file=file_path)
    
    def _detect_language(self, file_changes: List[Dict[str, Any]], repo_dir: Optional[str] = None) -> str:
        """Detect primary language from file changes or repository."""
        extensions = []
        for change in file_changes:
            path = change.get("path", "")
            if "." in path:
                ext = path.split(".")[-1].lower()
                extensions.append(ext)
        
        # Also check repository for common config files
        if repo_dir:
            if os.path.exists(os.path.join(repo_dir, "package.json")):
                return "javascript"
            elif os.path.exists(os.path.join(repo_dir, "requirements.txt")) or os.path.exists(os.path.join(repo_dir, "pyproject.toml")):
                return "python"
            elif os.path.exists(os.path.join(repo_dir, "go.mod")):
                return "go"
            elif os.path.exists(os.path.join(repo_dir, "Cargo.toml")):
                return "rust"
            elif os.path.exists(os.path.join(repo_dir, "pom.xml")):
                return "java"
        
        # Map extensions to languages
        if "py" in extensions:
            return "python"
        elif "js" in extensions or "ts" in extensions:
            return "javascript"
        elif "java" in extensions:
            return "java"
        elif "go" in extensions:
            return "go"
        elif "rs" in extensions:
            return "rust"
        else:
            return "generic"
    
    def _detect_test_command(self, repo_dir: str, language: str) -> Optional[str]:
        """Detect test command based on language and repository structure."""
        # Check for common test configuration files
        if language == "python":
            if os.path.exists(os.path.join(repo_dir, "pytest.ini")) or os.path.exists(os.path.join(repo_dir, "pyproject.toml")):
                return "pytest"
            elif os.path.exists(os.path.join(repo_dir, "setup.py")):
                return "python -m pytest || python -m unittest discover"
            else:
                return "python -m pytest tests/ || python -m unittest discover"
        
        elif language == "javascript":
            # Check package.json for test script
            package_json = os.path.join(repo_dir, "package.json")
            if os.path.exists(package_json):
                try:
                    with open(package_json, "r") as f:
                        package_data = json.load(f)
                        scripts = package_data.get("scripts", {})
                        if "test" in scripts:
                            return scripts["test"]
                except Exception:
                    pass
            return "npm test"
        
        elif language == "go":
            return "go test ./..."
        
        elif language == "rust":
            return "cargo test"
        
        elif language == "java":
            # Check for Maven or Gradle
            if os.path.exists(os.path.join(repo_dir, "pom.xml")):
                return "mvn test"
            elif os.path.exists(os.path.join(repo_dir, "build.gradle")):
                return "./gradlew test"
            else:
                return "mvn test || ./gradlew test"
        
        return None
    
    def _get_test_image(self, language: str) -> str:
        """Get appropriate Docker image for testing."""
        images = {
            "python": "python:3.11-slim",
            "javascript": "node:20-slim",
            "java": "openjdk:17-slim",
            "go": "golang:1.21-alpine",
            "rust": "rust:1.75-slim",
            "generic": "ubuntu:22.04"
        }
        return images.get(language, images["generic"])
    
    def _run_container_tests(
        self,
        image: str,
        repo_path: str,
        test_command: str,
        language: str
    ) -> Dict[str, Any]:
        """Run tests in a Docker container using subprocess."""
        try:
            # Prepare container command based on language
            if language == "python":
                # Install dependencies first
                setup_cmd = "pip install -r requirements.txt 2>/dev/null || pip install -r requirements-dev.txt 2>/dev/null || true"
                full_command = f"sh -c '{setup_cmd} && {test_command}'"
            elif language == "javascript":
                # Install dependencies first
                setup_cmd = "npm install 2>/dev/null || true"
                full_command = f"sh -c '{setup_cmd} && {test_command}'"
            elif language == "go":
                full_command = test_command
            elif language == "rust":
                full_command = test_command
            elif language == "java":
                full_command = test_command
            else:
                full_command = test_command
            
            logger.info("Running tests in container", command=full_command, image=image)
            
            # Use subprocess to run Docker container (more reliable than Python library)
            docker_cmd = [
                "docker", "run",
                "--rm",  # Remove container after execution
                "-v", f"{repo_path}:/workspace:rw",  # Mount repository
                "-w", "/workspace",  # Working directory
                "--memory", "2g",  # Memory limit
                image,
                "sh", "-c", full_command
            ]
            
            result = subprocess.run(
                docker_cmd,
                capture_output=True,
                text=True,
                timeout=300,  # 5 minute timeout
                env={**os.environ, "DOCKER_HOST": ""}  # Clean environment
            )
            
            output = result.stdout + result.stderr
            exit_code = result.returncode
            
            return {
                "passed": exit_code == 0,  # Will be refined by parsing
                "output": output,
                "exit_code": exit_code,
                "raw_output": output
            }
            
        except subprocess.TimeoutExpired as e:
            logger.error("Container execution timed out", error=str(e))
            return {
                "passed": False,
                "output": f"Test execution timed out after 300 seconds",
                "exit_code": -1,
                "raw_output": str(e)
            }
        except Exception as e:
            logger.error("Unexpected error running container", error=str(e))
            return {
                "passed": False,
                "output": str(e),
                "exit_code": -1,
                "raw_output": str(e)
            }
    
    def _parse_test_results(self, result: Dict[str, Any], language: str) -> Dict[str, Any]:
        """Parse test results from framework output."""
        output = result.get("raw_output", result.get("output", ""))
        exit_code = result.get("exit_code", 1)
        
        # Default values
        test_results = {
            "passed": exit_code == 0,
            "total": 0,
            "failed": 0,
            "coverage_change": None
        }
        
        if language == "python":
            # Parse pytest output
            # Example: "=== 5 passed, 2 failed in 0.12s ==="
            pytest_match = re.search(r'(\d+)\s+passed.*?(\d+)\s+failed', output)
            if pytest_match:
                passed_count = int(pytest_match.group(1))
                failed_count = int(pytest_match.group(2))
                test_results["total"] = passed_count + failed_count
                test_results["failed"] = failed_count
                test_results["passed"] = failed_count == 0
            else:
                # Try unittest format
                unittest_match = re.search(r'Ran\s+(\d+)\s+test', output)
                if unittest_match:
                    total = int(unittest_match.group(1))
                    failed = len(re.findall(r'FAILED|ERROR', output))
                    test_results["total"] = total
                    test_results["failed"] = failed
                    test_results["passed"] = failed == 0
        
        elif language == "javascript":
            # Parse Jest/Mocha output
            # Jest: "Tests: 5 passed, 2 failed"
            jest_match = re.search(r'Tests:\s+(\d+)\s+passed.*?(\d+)\s+failed', output)
            if jest_match:
                passed_count = int(jest_match.group(1))
                failed_count = int(jest_match.group(2))
                test_results["total"] = passed_count + failed_count
                test_results["failed"] = failed_count
                test_results["passed"] = failed_count == 0
            else:
                # Generic npm test
                test_results["passed"] = exit_code == 0
                if "FAIL" in output or "Error" in output:
                    test_results["failed"] = len(re.findall(r'FAIL|Error', output))
                    test_results["total"] = test_results["failed"] + (1 if test_results["passed"] else 0)
        
        elif language == "go":
            # Parse go test output
            # Example: "ok  	package	0.123s" or "FAIL	package	0.123s"
            ok_count = len(re.findall(r'^ok\s+', output, re.MULTILINE))
            fail_count = len(re.findall(r'^FAIL\s+', output, re.MULTILINE))
            test_results["total"] = ok_count + fail_count
            test_results["failed"] = fail_count
            test_results["passed"] = fail_count == 0
        
        elif language == "rust":
            # Parse cargo test output
            # Example: "test result: ok. 5 passed; 0 failed"
            rust_match = re.search(r'(\d+)\s+passed.*?(\d+)\s+failed', output)
            if rust_match:
                passed_count = int(rust_match.group(1))
                failed_count = int(rust_match.group(2))
                test_results["total"] = passed_count + failed_count
                test_results["failed"] = failed_count
                test_results["passed"] = failed_count == 0
        
        elif language == "java":
            # Parse Maven/Gradle output
            # Maven: "Tests run: 5, Failures: 2"
            maven_match = re.search(r'Tests run:\s+(\d+).*?Failures:\s+(\d+)', output)
            if maven_match:
                total = int(maven_match.group(1))
                failed = int(maven_match.group(2))
                test_results["total"] = total
                test_results["failed"] = failed
                test_results["passed"] = failed == 0
            else:
                test_results["passed"] = exit_code == 0
        
        # If we couldn't parse, use exit code as fallback
        if test_results["total"] == 0:
            test_results["passed"] = exit_code == 0
            if not test_results["passed"]:
                test_results["failed"] = 1
                test_results["total"] = 1
        
        return test_results
    
    def cleanup(self):
        """Clean up Docker resources."""
        try:
            # Prune stopped containers using subprocess
            subprocess.run(
                ["docker", "container", "prune", "-f"],
                capture_output=True,
                timeout=30
            )
            logger.info("Docker cleanup completed")
        except Exception as e:
            logger.error("Docker cleanup failed", error=str(e))
