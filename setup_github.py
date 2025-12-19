# FAT_HYBRID GitHub Repository Setup Script
# Run this script to create the FAT_HYBRID repository on GitHub

#!/usr/bin/env python3
"""
FAT_HYBRID Repository Setup Script
===================================

This script helps you create the FAT_HYBRID GitHub repository and push the packaged trading system.

Requirements:
- Git installed and configured
- GitHub CLI (gh) installed, OR manual repository creation
- GitHub personal access token (if using API)

Usage:
1. Make sure you're in the FAT_HYBRID_PACKAGE directory
2. Run: python setup_github.py
3. Follow the prompts

The script will:
- Create the GitHub repository
- Set up remote origin
- Push all files to GitHub
- Configure repository settings
"""

import os
import sys
import subprocess
import json
from pathlib import Path

def run_command(cmd, cwd=None, check=True):
    """Run a shell command and return the result"""
    try:
        result = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True)
        if check and result.returncode != 0:
            print(f"❌ Command failed: {cmd}")
            print(f"Error: {result.stderr}")
            return None
        return result
    except Exception as e:
        print(f"❌ Command execution failed: {e}")
        return None

def check_git_config():
    """Check if Git is configured properly"""
    print("🔍 Checking Git configuration...")

    # Check if Git is available
    result = run_command("git --version")
    if not result:
        print("❌ Git is not installed or not in PATH")
        return False

    # Check Git user name and email
    name_result = run_command("git config --global user.name")
    email_result = run_command("git config --global user.email")

    if not name_result or not name_result.stdout.strip():
        print("⚠️ Git user name not configured")
        name = input("Enter your GitHub username: ").strip()
        run_command(f'git config --global user.name "{name}"')

    if not email_result or not email_result.stdout.strip():
        print("⚠️ Git user email not configured")
        email = input("Enter your GitHub email: ").strip()
        run_command(f'git config --global user.email "{email}"')

    print("✅ Git configuration OK")
    return True

def create_repo_with_gh():
    """Try to create repository using GitHub CLI"""
    print("\n🔧 Attempting to create repository with GitHub CLI...")

    # Check if gh is available
    result = run_command("gh --version")
    if not result:
        print("⚠️ GitHub CLI not found. You'll need to create the repository manually.")
        return False

    # Check if user is authenticated
    auth_result = run_command("gh auth status")
    if not auth_result or "not logged in" in auth_result.stderr.lower():
        print("⚠️ Not logged in to GitHub CLI. Please run: gh auth login")
        return False

    # Create the repository
    create_result = run_command(
        'gh repo create FAT_HYBRID --public --description "FAT_HYBRID - Advanced Multi-Strategy Trading System with Grid, Ultra, and Institutional Traders" --source . --remote origin'
    )

    if create_result and create_result.returncode == 0:
        print("✅ Repository created successfully with GitHub CLI")
        return True
    else:
        print("❌ Failed to create repository with GitHub CLI")
        return False

def create_repo_manually():
    """Provide instructions for manual repository creation"""
    print("\n📋 MANUAL REPOSITORY CREATION INSTRUCTIONS:")
    print("=" * 60)
    print()
    print("1. Go to https://github.com and sign in to your account")
    print()
    print("2. Click the '+' icon in the top right → 'New repository'")
    print()
    print("3. Fill in the repository details:")
    print("   • Repository name: FAT_HYBRID")
    print("   • Description: FAT_HYBRID - Advanced Multi-Strategy Trading System with Grid, Ultra, and Institutional Traders")
    print("   • Make it Public")
    print("   • ⚠️ DO NOT initialize with README, .gitignore, or license")
    print()
    print("4. Click 'Create repository'")
    print()
    print("5. Copy the repository URL (should look like: https://github.com/yourusername/FAT_HYBRID.git)")
    print()
    print("6. Return to this script and paste the URL when prompted")
    print()
    print("=" * 60)

    repo_url = input("\nPaste your new repository URL: ").strip()

    if not repo_url:
        print("❌ No repository URL provided")
        return False

    # Set remote origin
    remote_result = run_command(f'git remote add origin "{repo_url}"')
    if not remote_result:
        print("❌ Failed to set remote origin")
        return False

    print("✅ Remote origin set successfully")
    return True

def push_to_github():
    """Push the code to GitHub"""
    print("\n📤 Pushing code to GitHub...")

    # Check if remote is set
    remote_result = run_command("git remote -v")
    if not remote_result or "origin" not in remote_result.stdout:
        print("❌ No remote origin configured")
        return False

    # Push to GitHub
    push_result = run_command("git push -u origin main")
    if not push_result:
        # Try with master branch
        push_result = run_command("git push -u origin master")
        if not push_result:
            print("❌ Failed to push to GitHub")
            return False

    print("✅ Code pushed to GitHub successfully!")
    return True

def setup_repo_settings():
    """Configure repository settings"""
    print("\n⚙️ Configuring repository settings...")

    # Add topics/tags
    topics_result = run_command('gh repo edit FAT_HYBRID --add-topic "trading" --add-topic "cryptocurrency" --add-topic "algorithmic-trading" --add-topic "bitget" --add-topic "python" --add-topic "finance"')

    if topics_result:
        print("✅ Repository topics added")
    else:
        print("⚠️ Could not add topics (GitHub CLI may not be configured)")

def main():
    """Main setup function"""
    print("🚀 FAT_HYBRID GitHub Repository Setup")
    print("=" * 50)

    # Check if we're in the right directory
    if not Path("traders").exists() or not Path("core").exists():
        print("❌ Error: Please run this script from the FAT_HYBRID_PACKAGE directory")
        sys.exit(1)

    # Check Git configuration
    if not check_git_config():
        print("❌ Git configuration issues. Please fix and try again.")
        sys.exit(1)

    # Try to create repo with GitHub CLI first
    repo_created = create_repo_with_gh()

    # If that fails, provide manual instructions
    if not repo_created:
        repo_created = create_repo_manually()

    if not repo_created:
        print("❌ Repository creation failed. Please try again.")
        sys.exit(1)

    # Push the code
    if not push_to_github():
        print("❌ Failed to push code to GitHub")
        sys.exit(1)

    # Setup additional settings
    setup_repo_settings()

    print("\n" + "=" * 60)
    print("🎉 SUCCESS! FAT_HYBRID repository is now live on GitHub!")
    print("=" * 60)
    print()
    print("📋 NEXT STEPS:")
    print("1. Visit your repository: https://github.com/YOUR_USERNAME/FAT_HYBRID")
    print("2. Check the README.md for setup instructions")
    print("3. Star the repository ⭐")
    print("4. Share with the community!")
    print()
    print("📊 REPOSITORY CONTENTS:")
    print("• 3 Complete Trading Bots (Grid, Ultra, Institutional)")
    print("• Full Core Engine with Real API Integration")
    print("• Comprehensive Documentation")
    print("• Production-Ready Configuration")
    print()
    print("Happy trading! 📈💰")

if __name__ == "__main__":
    main()
